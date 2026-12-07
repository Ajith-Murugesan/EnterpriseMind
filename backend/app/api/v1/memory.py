from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import delete, select

from app.api.dependencies import CurrentUser, DatabaseSession, require_permission
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.db.models import ConversationSummary, User, UserMemoryPreference
from app.schemas.memory import (
    ConversationMemoryResponse,
    ConversationMemorySummary,
    MemoryCleanupRequest,
    MemoryCleanupResponse,
    MemoryPreferenceInput,
    MemoryPreferenceListResponse,
    MemoryPreferenceResponse,
)
from app.services.context import build_conversation_context
from app.services.conversations import get_owned_conversation
from app.services.retention import retention_matrix, run_retention_cleanup

router = APIRouter()
AdminUser = Annotated[
    User,
    Depends(require_permission(PermissionCode.ADMIN_MANAGE)),
]


@router.get("/preferences", response_model=MemoryPreferenceListResponse)
async def list_preferences(
    session: DatabaseSession,
    user: CurrentUser,
) -> MemoryPreferenceListResponse:
    items = list(
        (
            await session.scalars(
                select(UserMemoryPreference)
                .where(UserMemoryPreference.user_id == user.id)
                .order_by(UserMemoryPreference.preference_key)
            )
        ).all()
    )
    return MemoryPreferenceListResponse(
        items=[MemoryPreferenceResponse.model_validate(item) for item in items]
    )


@router.put(
    "/preferences/{preference_key}",
    response_model=MemoryPreferenceResponse,
)
async def save_preference(
    preference_key: str,
    payload: MemoryPreferenceInput,
    session: DatabaseSession,
    user: CurrentUser,
) -> MemoryPreferenceResponse:
    if not preference_key.replace("_", "").isalnum() or len(preference_key) > 80:
        raise AppError(
            status_code=422,
            code="memory_preference_key_invalid",
            title="Preference key is invalid",
            detail="Use letters, numbers, and underscores for preference keys.",
        )
    item = await session.scalar(
        select(UserMemoryPreference).where(
            UserMemoryPreference.user_id == user.id,
            UserMemoryPreference.preference_key == preference_key,
        )
    )
    now = datetime.now(UTC)
    if item is None:
        item = UserMemoryPreference(
            user_id=user.id,
            preference_key=preference_key,
            preference_value=payload.value,
            source="explicit",
            created_at=now,
            updated_at=now,
        )
        session.add(item)
    else:
        item.preference_value = payload.value
        item.updated_at = now
    await session.commit()
    await session.refresh(item)
    return MemoryPreferenceResponse.model_validate(item)


@router.delete(
    "/preferences/{preference_key}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_preference(
    preference_key: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> Response:
    await session.execute(
        delete(UserMemoryPreference).where(
            UserMemoryPreference.user_id == user.id,
            UserMemoryPreference.preference_key == preference_key,
        )
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationMemoryResponse,
)
async def read_conversation_memory(
    conversation_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationMemoryResponse:
    await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
    )
    summaries = list(
        (
            await session.scalars(
                select(ConversationSummary)
                .where(ConversationSummary.conversation_id == conversation_id)
                .order_by(ConversationSummary.source_end_sequence)
            )
        ).all()
    )
    settings = get_settings()
    return ConversationMemoryResponse(
        conversation_id=conversation_id,
        summaries=[
            ConversationMemorySummary.model_validate(item, from_attributes=True)
            for item in summaries
        ],
        recent_message_limit=settings.memory_recent_message_limit,
        recent_message_ttl_seconds=settings.memory_recent_message_ttl_seconds,
    )


@router.post(
    "/conversations/{conversation_id}/regenerate",
    response_model=ConversationMemoryResponse,
)
async def regenerate_conversation_memory(
    conversation_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationMemoryResponse:
    await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
    )
    await session.execute(
        delete(ConversationSummary).where(
            ConversationSummary.conversation_id == conversation_id
        )
    )
    await build_conversation_context(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
    )
    await session.commit()
    return await read_conversation_memory(conversation_id, session, user)


@router.get("/retention")
async def read_retention_policy(_user: AdminUser) -> dict[str, int | str]:
    return retention_matrix()


@router.post("/cleanup", response_model=MemoryCleanupResponse)
async def cleanup_memory(
    payload: MemoryCleanupRequest,
    session: DatabaseSession,
    user: AdminUser,
) -> MemoryCleanupResponse:
    run = await run_retention_cleanup(
        session,
        requested_by_user_id=user.id,
        dry_run=payload.dry_run,
    )
    return MemoryCleanupResponse.model_validate(run)
