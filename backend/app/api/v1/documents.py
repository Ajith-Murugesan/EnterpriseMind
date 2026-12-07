from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import func, or_, select

from app.api.dependencies import DatabaseSession, require_permission
from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.db.models import (
    CollectionAccess,
    Document,
    DocumentCollection,
    DocumentProcessingAttempt,
    User,
)
from app.documents.storage import LocalDocumentStorage
from app.schemas.auth import MessageResponse
from app.schemas.documents import (
    CollectionCreate,
    CollectionResponse,
    CollectionShareRequest,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentPreviewResponse,
    DocumentResponse,
    ProcessingAttemptResponse,
    UploadBatchResponse,
)
from app.services.document_access import accessible_documents, get_accessible_document, is_admin
from app.services.documents import (
    delete_document_content,
    process_document,
    upload_documents,
)

router = APIRouter()
DocumentReader = Annotated[
    User,
    Depends(require_permission(PermissionCode.DOCUMENT_READ)),
]
DocumentManager = Annotated[
    User,
    Depends(require_permission(PermissionCode.DOCUMENT_MANAGE)),
]


@router.post("/upload", response_model=UploadBatchResponse)
async def upload_document_batch(
    session: DatabaseSession,
    user: DocumentManager,
    files: Annotated[list[UploadFile], File()],
    collection_id: Annotated[str | None, Form()] = None,
) -> UploadBatchResponse:
    results = await upload_documents(
        session,
        user=user,
        files=files,
        collection_id=collection_id,
        storage=LocalDocumentStorage(),
    )
    accepted_count = sum(result.accepted for result in results)
    return UploadBatchResponse(
        results=results,
        accepted_count=accepted_count,
        rejected_count=len(results) - accepted_count,
    )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    session: DatabaseSession,
    user: DocumentReader,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=160),
    document_status: str | None = Query(default=None, alias="status", max_length=30),
    collection_id: str | None = None,
) -> DocumentListResponse:
    conditions = [accessible_documents(user)]
    if search:
        conditions.append(Document.filename.ilike(f"%{search.strip()}%"))
    if document_status:
        conditions.append(Document.status == document_status.upper())
    if collection_id:
        conditions.append(Document.collection_id == collection_id)
    total = await session.scalar(
        select(func.count()).select_from(Document).where(*conditions)
    )
    documents = (
        await session.scalars(
            select(Document)
            .where(*conditions)
            .order_by(Document.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(document) for document in documents],
        page=page,
        page_size=page_size,
        total=total or 0,
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def read_document(
    document_id: str,
    session: DatabaseSession,
    user: DocumentReader,
) -> DocumentDetailResponse:
    document = await get_accessible_document(
        session,
        document_id=document_id,
        user=user,
    )
    attempts = (
        await session.scalars(
            select(DocumentProcessingAttempt)
            .where(DocumentProcessingAttempt.document_id == document.id)
            .order_by(DocumentProcessingAttempt.attempt_number.desc())
        )
    ).all()
    return DocumentDetailResponse(
        **DocumentResponse.model_validate(document).model_dump(),
        attempts=[
            ProcessingAttemptResponse.model_validate(attempt) for attempt in attempts
        ],
    )


@router.get("/{document_id}/preview", response_model=DocumentPreviewResponse)
async def preview_document(
    document_id: str,
    session: DatabaseSession,
    user: DocumentReader,
    max_characters: int = Query(default=20_000, ge=100, le=100_000),
) -> DocumentPreviewResponse:
    document = await get_accessible_document(
        session,
        document_id=document_id,
        user=user,
    )
    if not document.active_attempt_id:
        raise AppError(
            status_code=409,
            code="document_not_processed",
            title="Document is not ready",
            detail="Process the document before requesting its preview.",
        )
    attempt = await session.get(
        DocumentProcessingAttempt,
        document.active_attempt_id,
    )
    if attempt is None:
        raise AppError(
            status_code=409,
            code="document_preview_unavailable",
            title="Preview is unavailable",
            detail="The active extraction could not be found.",
        )
    return DocumentPreviewResponse(
        document_id=document.id,
        attempt_id=attempt.id,
        text=attempt.extracted_text[:max_characters],
        truncated=len(attempt.extracted_text) > max_characters,
    )


@router.post(
    "/{document_id}/process",
    response_model=ProcessingAttemptResponse,
)
async def process_uploaded_document(
    document_id: str,
    session: DatabaseSession,
    user: DocumentManager,
) -> ProcessingAttemptResponse:
    document = await get_accessible_document(
        session,
        document_id=document_id,
        user=user,
        manage=True,
    )
    attempt = await process_document(
        session,
        document=document,
        storage=LocalDocumentStorage(),
    )
    return ProcessingAttemptResponse.model_validate(attempt)


@router.post(
    "/{document_id}/replace",
    response_model=DocumentDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def replace_document(
    document_id: str,
    session: DatabaseSession,
    user: DocumentManager,
    file: Annotated[UploadFile, File()],
) -> DocumentDetailResponse:
    replaced = await get_accessible_document(
        session,
        document_id=document_id,
        user=user,
        manage=True,
    )
    results = await upload_documents(
        session,
        user=user,
        files=[file],
        collection_id=replaced.collection_id,
        storage=LocalDocumentStorage(),
        replaces_document=replaced,
    )
    result = results[0]
    if not result.accepted or result.document is None:
        raise AppError(
            status_code=422,
            code=result.error_code or "replacement_rejected",
            title="Replacement was rejected",
            detail=result.detail or "The replacement document was rejected.",
        )
    replacement = await session.get(Document, result.document.id)
    if replacement is None:
        raise RuntimeError("Accepted replacement document was not persisted.")
    attempt = await process_document(
        session,
        document=replacement,
        storage=LocalDocumentStorage(),
    )
    await session.refresh(replacement)
    return DocumentDetailResponse(
        **DocumentResponse.model_validate(replacement).model_dump(),
        attempts=[ProcessingAttemptResponse.model_validate(attempt)],
    )


@router.delete("/{document_id}", response_model=MessageResponse)
async def delete_document(
    document_id: str,
    session: DatabaseSession,
    user: DocumentManager,
) -> MessageResponse:
    document = await get_accessible_document(
        session,
        document_id=document_id,
        user=user,
        manage=True,
    )
    await delete_document_content(
        session,
        document=document,
        storage=LocalDocumentStorage(),
    )
    return MessageResponse(message="Document content deleted.")


@router.post(
    "/collections",
    response_model=CollectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_collection(
    payload: CollectionCreate,
    session: DatabaseSession,
    user: DocumentManager,
) -> CollectionResponse:
    normalized_name = payload.name.strip()
    existing = await session.scalar(
        select(DocumentCollection.id).where(
            DocumentCollection.owner_id == user.id,
            func.lower(DocumentCollection.name) == normalized_name.lower(),
        )
    )
    if existing is not None:
        raise AppError(
            status_code=409,
            code="collection_name_exists",
            title="Collection name already exists",
            detail="Choose a different collection name.",
        )
    collection = DocumentCollection(
        owner_id=user.id,
        name=normalized_name,
        description=payload.description.strip(),
    )
    session.add(collection)
    await session.commit()
    await session.refresh(collection)
    return CollectionResponse.model_validate(collection)


@router.get("/collections/all", response_model=list[CollectionResponse])
async def list_collections(
    session: DatabaseSession,
    user: DocumentReader,
) -> list[CollectionResponse]:
    access_exists = select(CollectionAccess.collection_id).where(
        CollectionAccess.user_id == user.id
    )
    condition = (
        DocumentCollection.id.is_not(None)
        if is_admin(user)
        else or_(
            DocumentCollection.owner_id == user.id,
            DocumentCollection.id.in_(access_exists),
        )
    )
    collections = (
        await session.scalars(
            select(DocumentCollection)
            .where(condition)
            .order_by(DocumentCollection.name)
        )
    ).all()
    return [
        CollectionResponse.model_validate(collection) for collection in collections
    ]


@router.put(
    "/collections/{collection_id}/access",
    response_model=MessageResponse,
)
async def share_collection(
    collection_id: str,
    payload: CollectionShareRequest,
    session: DatabaseSession,
    user: DocumentManager,
) -> MessageResponse:
    collection = await session.get(DocumentCollection, collection_id)
    if collection is None or (
        collection.owner_id != user.id
        and not is_admin(user)
    ):
        raise AppError(
            status_code=404,
            code="collection_not_found",
            title="Collection was not found",
            detail="The requested collection does not exist or is not manageable.",
        )
    recipient = await session.scalar(select(User).where(User.email == payload.email))
    if recipient is None:
        raise AppError(
            status_code=404,
            code="user_not_found",
            title="User was not found",
            detail="No active user has that email address.",
        )
    existing = await session.scalar(
        select(CollectionAccess).where(
            CollectionAccess.collection_id == collection.id,
            CollectionAccess.user_id == recipient.id,
        )
    )
    if existing is None:
        session.add(
            CollectionAccess(
                collection_id=collection.id,
                user_id=recipient.id,
                permission=payload.permission,
                granted_by_user_id=user.id,
                created_at=datetime.now(UTC),
            )
        )
    else:
        existing.permission = payload.permission
        existing.granted_by_user_id = user.id
    await session.commit()
    return MessageResponse(message="Collection access updated.")
