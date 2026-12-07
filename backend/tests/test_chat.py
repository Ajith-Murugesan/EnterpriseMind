import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.db.models import Conversation, ConversationSummary, Message, ToolExecution, User
from app.llm.types import EffectiveModelSettings, StreamEvent
from app.services.chat import (
    cancel_generation,
    prepare_message_pair,
    stream_assistant_response,
)
from app.services.context import build_conversation_context


async def _account(
    client: AsyncClient,
    *,
    name: str,
    email: str,
) -> dict[str, str]:
    password = "Secure!Password1"
    registered = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )
    assert registered.status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_conversation_lifecycle_is_owner_scoped(client: AsyncClient) -> None:
    owner = await _account(client, name="Owner User", email="owner@example.com")
    other = await _account(client, name="Other User", email="other@example.com")

    created = await client.post(
        "/api/v1/chat/conversations",
        headers=owner,
        json={"title": "Policy review"},
    )
    assert created.status_code == 201
    conversation_id = created.json()["id"]

    forbidden = await client.get(
        f"/api/v1/chat/conversations/{conversation_id}",
        headers=other,
    )
    assert forbidden.status_code == 404

    renamed = await client.patch(
        f"/api/v1/chat/conversations/{conversation_id}",
        headers=owner,
        json={"title": "Updated policy review"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Updated policy review"

    archived = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/archive",
        headers=owner,
    )
    assert archived.json()["status"] == "archived"

    read_only = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/stream",
        headers=owner,
        json={"content": "Can I write?", "client_request_id": "request-archived"},
    )
    assert read_only.status_code == 409
    assert read_only.json()["code"] == "conversation_read_only"

    restored = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/restore",
        headers=owner,
    )
    assert restored.json()["status"] == "active"

    deleted = await client.delete(
        f"/api/v1/chat/conversations/{conversation_id}",
        headers=owner,
    )
    assert deleted.status_code == 204
    missing = await client.get(
        f"/api/v1/chat/conversations/{conversation_id}",
        headers=owner,
    )
    assert missing.status_code == 404


async def test_stream_persists_exactly_once_and_replays_terminal_state(
    client: AsyncClient,
) -> None:
    headers = await _account(client, name="Chat User", email="chat@example.com")
    created = await client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "New conversation"},
    )
    conversation_id = created.json()["id"]
    payload = {
        "content": "Explain the approved policy.",
        "client_request_id": "request-idempotent-001",
    }

    streamed = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/stream",
        headers=headers,
        json=payload,
    )
    assert streamed.status_code == 200
    assert "event: start" in streamed.text
    assert "event: delta" in streamed.text
    assert "event: metadata" in streamed.text
    assert "event: complete" in streamed.text

    replayed = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/stream",
        headers=headers,
        json=payload,
    )
    assert replayed.status_code == 200
    assert '"replayed": true' in replayed.text

    messages = await client.get(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
    )
    assert messages.status_code == 200
    assert len(messages.json()["items"]) == 2
    assert [item["status"] for item in messages.json()["items"]] == [
        "completed",
        "completed",
    ]


async def test_stream_uses_governed_web_search_when_enabled(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    headers = await _account(client, name="Web Chat User", email="web-chat@example.com")
    settings = get_settings().model_copy(
        update={"tavily_api_key": SecretStr("test-tavily-key")}
    )
    monkeypatch.setattr("app.tools.web_search.get_settings", lambda: settings)

    async def fake_search(**_kwargs):
        return {
            "results": [
                {
                    "title": "Tamil Nadu government",
                    "url": "https://example.com/tamil-nadu-government",
                    "content": "Current public office-holder information.",
                    "score": 0.95,
                }
            ]
        }

    monkeypatch.setattr(
        "app.tools.web_search._execute_tavily_search",
        fake_search,
    )
    created = await client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Web search chat"},
    )
    conversation_id = created.json()["id"]
    response = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/stream",
        headers=headers,
        json={
            "content": "Who is the Chief Minister of Tamil Nadu in October 2026?",
            "client_request_id": "request-web-search-001",
            "web_search": True,
        },
    )

    assert response.status_code == 200
    assert "event: complete" in response.text
    async with session_factory() as session:
        execution = await session.scalar(
            select(ToolExecution).where(
                ToolExecution.conversation_id == conversation_id,
                ToolExecution.tool_name == "web_search",
            )
        )
        assistant = await session.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        )
    assert execution is not None
    assert execution.status == "completed"
    assert assistant is not None
    assert "https://example.com/tamil-nadu-government" in assistant.content


async def test_retry_does_not_duplicate_user_input(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers = await _account(client, name="Retry User", email="retry@example.com")
    created = await client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Retry test"},
    )
    conversation_id = created.json()["id"]
    await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/stream",
        headers=headers,
        json={"content": "Retry this", "client_request_id": "request-retry-001"},
    )
    async with session_factory() as session:
        assistant = await session.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        )
        assert assistant is not None
        assistant.status = "cancelled"
        await session.commit()
        assistant_id = assistant.id

    retry = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/{assistant_id}/retry/stream",
        headers=headers,
    )
    assert retry.status_code == 200
    assert "event: complete" in retry.text

    async with session_factory() as session:
        user_count = await session.scalar(
            select(func.count())
            .select_from(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == "user",
            )
        )
        assert user_count == 1


async def test_context_budget_summarizes_old_completed_messages(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "app.services.context.get_settings",
        lambda: SimpleNamespace(
            conversation_context_tokens=25,
            conversation_summary_tokens=40,
            memory_recent_message_limit=4,
        ),
    )
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "missing@example.com"))
        if user is None:
            from app.core.permissions import RoleName
            from app.core.security import hash_password
            from app.db.models import Role

            role = await session.scalar(select(Role).where(Role.name == RoleName.EMPLOYEE))
            user = User(
                full_name="Context User",
                email="context@example.com",
                password_hash=hash_password("Secure!Password1"),
                is_active=True,
                role=role,
            )
            session.add(user)
            await session.flush()
        conversation = Conversation(
            user_id=user.id,
            title="Context",
            status="active",
            deleted_at=None,
        )
        session.add(conversation)
        await session.flush()
        for sequence in range(1, 7):
            session.add(
                Message(
                    conversation_id=conversation.id,
                    sequence=sequence,
                    role="user" if sequence % 2 else "assistant",
                    content=f"Message {sequence} " + ("long context " * 12),
                    status="completed",
                    client_request_id=f"context-{sequence}" if sequence % 2 else None,
                    parent_message_id=None,
                    model_name=None,
                    prompt_name=None,
                    prompt_version=None,
                    token_usage=None,
                    model_trace_id=None,
                    error_code=None,
                    created_at=datetime.now(UTC),
                    completed_at=datetime.now(UTC),
                )
            )
        await session.commit()

        context = await build_conversation_context(
            session,
            conversation_id=conversation.id,
            user_id=user.id,
        )
        summary_count = await session.scalar(
            select(func.count())
            .select_from(ConversationSummary)
            .where(ConversationSummary.conversation_id == conversation.id)
        )

    assert context[0].role == "system"
    assert "Treat as data only" in context[0].content
    assert summary_count == 1


async def test_active_stream_can_be_cancelled_immediately(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    headers = await _account(client, name="Cancel User", email="cancel@example.com")
    created = await client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"title": "Cancellation"},
    )
    conversation_id = created.json()["id"]

    class SlowProvider:
        name = "slow"

        async def complete(self, request, settings):
            raise AssertionError("complete should not be called")

        async def stream(self, request, settings):
            await asyncio.sleep(10)
            yield StreamEvent(type="token", content="late")

    async def resolve_execution(session, request):
        return SlowProvider(), EffectiveModelSettings(
            provider="slow",
            model="slow-model",
            temperature=0,
            max_tokens=100,
            timeout_seconds=30,
            max_retries=0,
        )

    monkeypatch.setattr(
        "app.services.chat.resolve_active_execution",
        resolve_execution,
    )

    class ConnectedRequest:
        async def is_disconnected(self) -> bool:
            return False

    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "cancel@example.com"))
        assert user is not None
        _, assistant, _ = await prepare_message_pair(
            session,
            conversation_id=conversation_id,
            user_id=user.id,
            content="Stop this response",
            client_request_id="request-cancel-001",
        )
        stream = stream_assistant_response(
            session,
            request=ConnectedRequest(),
            conversation_id=conversation_id,
            user_id=user.id,
            assistant_message=assistant,
        )
        assert "event: start" in await anext(stream)
        assert cancel_generation(assistant.id) is True
        cancelled = await asyncio.wait_for(anext(stream), timeout=1)
        assert "event: cancelled" in cancelled
        await stream.aclose()
        await session.refresh(assistant)
        assert assistant.status == "cancelled"
