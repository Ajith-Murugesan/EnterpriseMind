import logging
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Conversation
from app.services.memory import get_memory_repository

logger = logging.getLogger(__name__)


async def get_owned_conversation(
    session: AsyncSession,
    *,
    conversation_id: str,
    user_id: str,
    include_deleted: bool = False,
    for_update: bool = False,
) -> Conversation:
    query = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    )
    if not include_deleted:
        query = query.where(Conversation.status != "deleted")
    if for_update:
        query = query.with_for_update()
    conversation = await session.scalar(query)
    if conversation is None:
        raise AppError(
            status_code=404,
            code="conversation_not_found",
            title="Conversation was not found",
            detail="The requested conversation does not exist or is not accessible.",
        )
    return conversation


async def list_owned_conversations(
    session: AsyncSession,
    *,
    user_id: str,
    page: int,
    page_size: int,
    archived: bool,
    search: str | None,
) -> tuple[list[Conversation], int]:
    filters = [
        Conversation.user_id == user_id,
        Conversation.status == ("archived" if archived else "active"),
    ]
    if search:
        filters.append(Conversation.title.ilike(f"%{search.strip()}%"))
    total = await session.scalar(select(func.count()).select_from(Conversation).where(*filters))
    items = (
        await session.scalars(
            select(Conversation)
            .where(*filters)
            .order_by(Conversation.updated_at.desc(), Conversation.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return list(items), total or 0


async def transition_conversation(
    session: AsyncSession,
    *,
    conversation: Conversation,
    target_status: str,
) -> Conversation:
    allowed = {
        ("active", "archived"),
        ("archived", "active"),
    }
    if (conversation.status, target_status) not in allowed:
        raise AppError(
            status_code=409,
            code="conversation_transition_invalid",
            title="Conversation status cannot be changed",
            detail=f"Cannot move a {conversation.status} conversation to {target_status}.",
        )
    conversation.status = target_status
    conversation.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(conversation)
    return conversation


async def delete_conversation(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    settings = get_settings()
    if settings.conversation_soft_delete:
        conversation.status = "deleted"
        conversation.deleted_at = datetime.now(UTC)
        conversation.updated_at = conversation.deleted_at
    else:
        await session.execute(delete(Conversation).where(Conversation.id == conversation.id))
    await session.commit()
    await get_memory_repository().invalidate_conversation(
        user_id=conversation.user_id,
        conversation_id=conversation.id,
    )
    logger.info(
        "conversation_deleted",
        extra={
            "conversation_id": conversation.id,
            "soft_delete": settings.conversation_soft_delete,
        },
    )
