from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DatabaseSession
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Conversation, Message
from app.schemas.auth import MessageResponse as OperationResponse
from app.schemas.chat import (
    ChatStreamRequest,
    ConversationCreate,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdate,
    GroundedChatRequest,
    MessageListResponse,
    MessageResponse,
)
from app.services.chat import (
    cancel_generation,
    complete_grounded_message,
    prepare_message_pair,
    prepare_retry,
    stream_assistant_response,
)
from app.services.conversations import (
    delete_conversation,
    get_owned_conversation,
    list_owned_conversations,
    transition_conversation,
)
from app.services.rag import get_authorized_message_citations

router = APIRouter()


async def _message_response(
    session: DatabaseSession,
    *,
    message: Message,
    user: CurrentUser,
) -> MessageResponse:
    citations, citation_status = await get_authorized_message_citations(
        session,
        message=message,
        user=user,
    )
    values = {
        key: getattr(message, key)
        for key in MessageResponse.model_fields
        if key not in {"citations", "citation_status"}
    }
    return MessageResponse(
        **values,
        citations=citations,
        citation_status=citation_status,
    )


@router.post(
    "/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreate,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationResponse:
    conversation = Conversation(
        user_id=user.id,
        title=payload.title.strip(),
        status="active",
        deleted_at=None,
    )
    session.add(conversation)
    await session.commit()
    await session.refresh(conversation)
    return ConversationResponse.model_validate(conversation)


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    session: DatabaseSession,
    user: CurrentUser,
    page: int = Query(default=1, ge=1),
    page_size: int | None = Query(default=None, ge=1, le=100),
    archived: bool = False,
    search: str | None = Query(default=None, max_length=160),
) -> ConversationListResponse:
    effective_page_size = page_size or get_settings().conversation_page_size
    items, total = await list_owned_conversations(
        session,
        user_id=user.id,
        page=page,
        page_size=effective_page_size,
        archived=archived,
        search=search,
    )
    return ConversationListResponse(
        items=[ConversationResponse.model_validate(item) for item in items],
        page=page,
        page_size=effective_page_size,
        total=total,
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
)
async def read_conversation(
    conversation_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationDetailResponse:
    conversation = await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
    )
    messages = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.sequence)
        )
    ).all()
    return ConversationDetailResponse(
        **ConversationResponse.model_validate(conversation).model_dump(),
        messages=[
            await _message_response(session, message=message, user=user)
            for message in messages
        ],
    )


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
)
async def rename_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationResponse:
    conversation = await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
        for_update=True,
    )
    conversation.title = payload.title.strip()
    await session.commit()
    await session.refresh(conversation)
    return ConversationResponse.model_validate(conversation)


@router.post(
    "/conversations/{conversation_id}/archive",
    response_model=ConversationResponse,
)
async def archive_conversation(
    conversation_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationResponse:
    conversation = await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
        for_update=True,
    )
    return ConversationResponse.model_validate(
        await transition_conversation(
            session,
            conversation=conversation,
            target_status="archived",
        )
    )


@router.post(
    "/conversations/{conversation_id}/restore",
    response_model=ConversationResponse,
)
async def restore_conversation(
    conversation_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationResponse:
    conversation = await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
        for_update=True,
    )
    return ConversationResponse.model_validate(
        await transition_conversation(
            session,
            conversation=conversation,
            target_status="active",
        )
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_conversation(
    conversation_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> Response:
    conversation = await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
        for_update=True,
    )
    await delete_conversation(session, conversation)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessageListResponse,
)
async def list_messages(
    conversation_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> MessageListResponse:
    conversation = await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
    )
    messages = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.sequence)
        )
    ).all()
    return MessageListResponse(
        items=[
            await _message_response(session, message=message, user=user)
            for message in messages
        ]
    )


@router.post(
    "/conversations/{conversation_id}/messages/grounded",
    response_model=MessageResponse,
)
async def create_grounded_message(
    conversation_id: str,
    payload: GroundedChatRequest,
    session: DatabaseSession,
    user: CurrentUser,
) -> MessageResponse:
    assistant = await complete_grounded_message(
        session,
        conversation_id=conversation_id,
        user=user,
        payload=payload,
    )
    return await _message_response(session, message=assistant, user=user)


@router.post("/conversations/{conversation_id}/messages/stream")
async def stream_message(
    conversation_id: str,
    payload: ChatStreamRequest,
    request: Request,
    session: DatabaseSession,
    user: CurrentUser,
) -> StreamingResponse:
    _, assistant, _ = await prepare_message_pair(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
        content=payload.content,
        client_request_id=payload.client_request_id,
    )
    return StreamingResponse(
        stream_assistant_response(
            session,
            request=request,
            conversation_id=conversation_id,
            user_id=user.id,
            assistant_message=assistant,
            web_search=payload.web_search,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/conversations/{conversation_id}/messages/{message_id}/retry/stream")
async def retry_message(
    conversation_id: str,
    message_id: str,
    request: Request,
    session: DatabaseSession,
    user: CurrentUser,
) -> StreamingResponse:
    assistant, web_search = await prepare_retry(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
        assistant_message_id=message_id,
    )
    return StreamingResponse(
        stream_assistant_response(
            session,
            request=request,
            conversation_id=conversation_id,
            user_id=user.id,
            assistant_message=assistant,
            web_search=web_search,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/conversations/{conversation_id}/messages/{message_id}/cancel",
    response_model=OperationResponse,
)
async def cancel_message(
    conversation_id: str,
    message_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> OperationResponse:
    await get_owned_conversation(
        session,
        conversation_id=conversation_id,
        user_id=user.id,
    )
    message = await session.scalar(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
        )
    )
    if message is None:
        raise AppError(
            status_code=404,
            code="message_not_found",
            title="Message was not found",
            detail="The requested assistant message does not exist.",
        )
    if not cancel_generation(message_id):
        raise AppError(
            status_code=409,
            code="generation_not_active",
            title="Generation is not active",
            detail="The assistant response is no longer being generated.",
        )
    return OperationResponse(message="Cancellation requested.")
