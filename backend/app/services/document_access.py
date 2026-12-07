from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.db.models import CollectionAccess, Document, DocumentCollection, User


def is_admin(user: User) -> bool:
    return PermissionCode.ADMIN_MANAGE in {permission.code for permission in user.role.permissions}


def accessible_documents(user: User, *, manage: bool = False):
    collection_access = exists(
        select(CollectionAccess.id).where(
            CollectionAccess.collection_id == Document.collection_id,
            CollectionAccess.user_id == user.id,
            *(
                [CollectionAccess.permission == "manage"]
                if manage
                else []
            ),
        )
    )
    collection_owner = exists(
        select(DocumentCollection.id).where(
            DocumentCollection.id == Document.collection_id,
            DocumentCollection.owner_id == user.id,
        )
    )
    if is_admin(user):
        return Document.status != "DELETED"
    return and_(
        Document.status != "DELETED",
        or_(Document.owner_id == user.id, collection_owner, collection_access),
    )


def accessible_collections(user: User):
    collection_access = exists(
        select(CollectionAccess.id).where(
            CollectionAccess.collection_id == DocumentCollection.id,
            CollectionAccess.user_id == user.id,
        )
    )
    if is_admin(user):
        return DocumentCollection.id.is_not(None)
    return or_(DocumentCollection.owner_id == user.id, collection_access)


async def get_accessible_document(
    session: AsyncSession,
    *,
    document_id: str,
    user: User,
    manage: bool = False,
) -> Document:
    document = await session.scalar(
        select(Document).where(
            Document.id == document_id,
            accessible_documents(user, manage=manage),
        )
    )
    if document is None:
        raise AppError(
            status_code=404,
            code="document_not_found",
            title="Document was not found",
            detail="The requested document does not exist or is not accessible.",
        )
    return document
