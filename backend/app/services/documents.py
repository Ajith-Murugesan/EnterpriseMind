import hashlib
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import (
    CollectionAccess,
    Document,
    DocumentChunk,
    DocumentCollection,
    DocumentProcessingAttempt,
    DocumentProcessingEvent,
    User,
)
from app.documents.chunking import ChunkingError, chunk_document
from app.documents.parsers import (
    DocumentParseError,
    detect_mime_type,
    parser_for_extension,
)
from app.documents.storage import LocalDocumentStorage, build_storage_key
from app.embeddings.providers import get_embedding_provider
from app.embeddings.types import EmbeddingError
from app.schemas.documents import DocumentResponse, UploadResult
from app.services.document_access import get_accessible_document, is_admin

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}
CLAIMED_MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
    ".txt": {"text/plain"},
    ".md": {"text/plain", "text/markdown"},
    ".markdown": {"text/plain", "text/markdown"},
}


def safe_filename(value: str | None) -> str:
    if not value:
        raise DocumentParseError("filename_missing", "The uploaded file has no filename.")
    if value != Path(value).name or "/" in value or "\\" in value:
        raise DocumentParseError(
            "unsafe_filename",
            "The filename contains an unsafe path.",
        )
    sanitized = re.sub(r"[\x00-\x1f\x7f]", "", value).strip()
    if not sanitized or len(sanitized) > 255:
        raise DocumentParseError(
            "filename_invalid",
            "The filename is empty or exceeds 255 characters.",
        )
    return sanitized


async def upload_documents(
    session: AsyncSession,
    *,
    user: User,
    files: list[UploadFile],
    collection_id: str | None,
    storage: LocalDocumentStorage,
    replaces_document: Document | None = None,
) -> list[UploadResult]:
    settings = get_settings()
    if len(files) > settings.document_max_batch_files:
        raise AppError(
            status_code=422,
            code="upload_batch_too_large",
            title="Too many files",
            detail=f"Upload at most {settings.document_max_batch_files} files per request.",
        )
    if collection_id:
        collection = await session.get(DocumentCollection, collection_id)
        shared_management = await session.scalar(
            select(CollectionAccess.id).where(
                CollectionAccess.collection_id == collection_id,
                CollectionAccess.user_id == user.id,
                CollectionAccess.permission == "manage",
            )
        )
        if collection is None or (
            collection.owner_id != user.id
            and not is_admin(user)
            and shared_management is None
        ):
            raise AppError(
                status_code=404,
                code="collection_not_found",
                title="Collection was not found",
                detail="The requested collection does not exist or is not manageable.",
            )

    results: list[UploadResult] = []
    for file in files:
        try:
            filename = safe_filename(file.filename)
            extension = Path(filename).suffix.lower()
            if extension not in SUPPORTED_EXTENSIONS:
                raise DocumentParseError(
                    "unsupported_format",
                    "Supported formats are PDF, DOCX, TXT, and Markdown.",
                )
            content = await file.read(settings.document_max_file_bytes + 1)
            if not content:
                raise DocumentParseError("empty_file", "The uploaded file is empty.")
            if len(content) > settings.document_max_file_bytes:
                raise DocumentParseError(
                    "file_too_large",
                    f"The file exceeds {settings.document_max_file_bytes} bytes.",
                )
            detected_mime = detect_mime_type(extension, content)
            claimed_mime = (file.content_type or "").split(";", maxsplit=1)[0].lower()
            if (
                claimed_mime
                and claimed_mime != "application/octet-stream"
                and claimed_mime not in CLAIMED_MIME_TYPES[extension]
            ):
                raise DocumentParseError(
                    "mime_mismatch",
                    "The declared file type does not match the filename.",
                )
            checksum = hashlib.sha256(content).hexdigest()
            duplicate = await session.scalar(
                select(Document.id).where(
                    Document.owner_id == user.id,
                    Document.checksum_sha256 == checksum,
                    Document.status != "DELETED",
                )
            )
            if duplicate:
                raise DocumentParseError(
                    "duplicate_document",
                    "This document has already been uploaded.",
                )

            document_id = str(uuid.uuid4())
            storage_key = build_storage_key(document_id, extension)
            storage.write(storage_key, content)
            document = Document(
                id=document_id,
                owner_id=user.id,
                collection_id=collection_id,
                filename=filename,
                extension=extension,
                detected_mime_type=detected_mime,
                storage_key=storage_key,
                size_bytes=len(content),
                checksum_sha256=checksum,
                status="UPLOADED",
                active_attempt_id=None,
                replaces_document_id=(
                    replaces_document.id if replaces_document is not None else None
                ),
                version=(replaces_document.version + 1 if replaces_document else 1),
                deleted_at=None,
            )
            session.add(document)
            session.add(
                DocumentProcessingEvent(
                    document_id=document.id,
                    attempt_id=None,
                    from_status=None,
                    to_status="UPLOADED",
                    error_code=None,
                    detail="Document uploaded and validated.",
                    created_at=datetime.now(UTC),
                )
            )
            await session.commit()
            await session.refresh(document)
            results.append(
                UploadResult(
                    filename=filename,
                    accepted=True,
                    document=DocumentResponse.model_validate(document),
                )
            )
        except DocumentParseError as error:
            await session.rollback()
            results.append(
                UploadResult(
                    filename=file.filename or "unnamed",
                    accepted=False,
                    error_code=error.code,
                    detail=error.detail,
                )
            )
    return results


async def process_document(
    session: AsyncSession,
    *,
    document: Document,
    storage: LocalDocumentStorage,
) -> DocumentProcessingAttempt:
    if document.status == "PROCESSING":
        raise AppError(
            status_code=409,
            code="document_already_processing",
            title="Document is already processing",
            detail="Wait for the current processing attempt to finish.",
        )
    attempt_number = (
        await session.scalar(
            select(func.max(DocumentProcessingAttempt.attempt_number)).where(
                DocumentProcessingAttempt.document_id == document.id
            )
        )
        or 0
    ) + 1
    previous_status = document.status
    attempt = DocumentProcessingAttempt(
        document_id=document.id,
        attempt_number=attempt_number,
        status="PROCESSING",
        extracted_text="",
        extraction_metadata={},
        chunk_count=0,
        error_code=None,
        error_detail=None,
        started_at=datetime.now(UTC),
        completed_at=None,
    )
    session.add(attempt)
    await session.flush()
    document.status = "PROCESSING"
    session.add(
        DocumentProcessingEvent(
            document_id=document.id,
            attempt_id=attempt.id,
            from_status=previous_status,
            to_status="PROCESSING",
            error_code=None,
            detail=f"Processing attempt {attempt_number} started.",
            created_at=attempt.started_at,
        )
    )
    await session.commit()

    try:
        parsed = parser_for_extension(document.extension).parse(
            storage.read(document.storage_key)
        )
        settings = get_settings()
        if len(parsed.text) > settings.document_max_text_characters:
            raise DocumentParseError(
                "extracted_content_too_large",
                "Extracted text exceeds the configured content limit.",
            )
        chunks = chunk_document(parsed)
        provider = get_embedding_provider()
        vectors = await provider.embed_documents([chunk.content for chunk in chunks])
        if any(len(vector) != provider.descriptor.dimension for vector in vectors):
            raise EmbeddingError(
                code="embedding_dimension_mismatch",
                detail="The embedding provider returned an unexpected vector dimension.",
                retryable=False,
            )
        now = datetime.now(UTC)
        for chunk, vector in zip(chunks, vectors, strict=True):
            session.add(
                DocumentChunk(
                    document_id=document.id,
                    attempt_id=attempt.id,
                    chunk_index=chunk.index,
                    content=chunk.content,
                    page_number=chunk.page_number,
                    section=chunk.section,
                    chunk_metadata={
                        "filename": document.filename,
                        "owner_id": document.owner_id,
                        "uploaded_at": document.created_at.isoformat(),
                    },
                    is_active=False,
                    embedding=vector,
                    embedding_model=provider.descriptor.model,
                    embedding_version=provider.descriptor.version,
                    embedding_dimension=provider.descriptor.dimension,
                    embedding_normalized=provider.descriptor.normalized,
                    embedded_at=now,
                    created_at=now,
                )
            )
        await session.flush()
        await session.execute(
            update(DocumentChunk)
            .where(
                DocumentChunk.document_id == document.id,
                DocumentChunk.attempt_id != attempt.id,
            )
            .values(is_active=False)
        )
        await session.execute(
            update(DocumentChunk)
            .where(DocumentChunk.attempt_id == attempt.id)
            .values(is_active=True)
        )
        attempt.status = "COMPLETED"
        attempt.extracted_text = parsed.text
        attempt.extraction_metadata = parsed.metadata
        attempt.chunk_count = len(chunks)
        attempt.completed_at = now
        document.status = "COMPLETED"
        document.active_attempt_id = attempt.id
        document.updated_at = now
        session.add(
            DocumentProcessingEvent(
                document_id=document.id,
                attempt_id=attempt.id,
                from_status="PROCESSING",
                to_status="COMPLETED",
                error_code=None,
                detail=f"Activated {len(chunks)} extracted chunks.",
                created_at=now,
            )
        )
        if document.replaces_document_id:
            replaced = await session.get(Document, document.replaces_document_id)
            if replaced is not None:
                replaced.status = "DELETED"
                replaced.deleted_at = now
                await session.execute(
                    update(DocumentChunk)
                    .where(DocumentChunk.document_id == replaced.id)
                    .values(is_active=False)
                )
                storage.delete(replaced.storage_key)
        await session.commit()
    except (DocumentParseError, ChunkingError, EmbeddingError, OSError) as error:
        now = datetime.now(UTC)
        code = (
            error.code
            if isinstance(error, (DocumentParseError, EmbeddingError))
            else "processing_failed"
        )
        detail = str(error)[:500]
        attempt.status = "FAILED"
        attempt.error_code = code
        attempt.error_detail = detail
        attempt.completed_at = now
        document.status = "FAILED"
        document.updated_at = now
        session.add(
            DocumentProcessingEvent(
                document_id=document.id,
                attempt_id=attempt.id,
                from_status="PROCESSING",
                to_status="FAILED",
                error_code=code,
                detail=detail,
                created_at=now,
            )
        )
        await session.commit()
    await session.refresh(attempt)
    return attempt


async def delete_document_content(
    session: AsyncSession,
    *,
    document: Document,
    storage: LocalDocumentStorage,
) -> None:
    now = datetime.now(UTC)
    previous_status = document.status
    storage.delete(document.storage_key)
    await session.execute(
        delete(DocumentChunk).where(DocumentChunk.document_id == document.id)
    )
    attempts = (
        await session.scalars(
            select(DocumentProcessingAttempt).where(
                DocumentProcessingAttempt.document_id == document.id
            )
        )
    ).all()
    for attempt in attempts:
        attempt.extracted_text = ""
        attempt.extraction_metadata = {}
        attempt.chunk_count = 0
    document.status = "DELETED"
    document.active_attempt_id = None
    document.deleted_at = now
    document.updated_at = now
    session.add(
        DocumentProcessingEvent(
            document_id=document.id,
            attempt_id=None,
            from_status=previous_status,
            to_status="DELETED",
            error_code=None,
            detail="Original content and active chunks removed.",
            created_at=now,
        )
    )
    await session.commit()


async def resolve_document_for_management(
    session: AsyncSession,
    *,
    document_id: str,
    user: User,
) -> Document:
    return await get_accessible_document(
        session,
        document_id=document_id,
        user=user,
        manage=True,
    )
