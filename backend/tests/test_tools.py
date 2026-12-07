import asyncio
from contextlib import suppress
from pathlib import Path

from httpx import AsyncClient
from pydantic import BaseModel, SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.permissions import PermissionCode, RoleName
from app.db.models import (
    EmailDraft,
    EmailDraftRevision,
    Role,
    SupportTicket,
    ToolExecution,
    User,
)
from app.documents.storage import LocalDocumentStorage
from app.services.tools import invoke_tool
from app.tools.registry import ToolRegistry
from app.tools.types import (
    ApprovalPolicy,
    SideEffectClass,
    ToolDefinition,
)

PASSWORD = "Secure!Password1"


async def _account(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    name: str,
    email: str,
    role: RoleName,
) -> dict[str, str]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        target_role = await session.scalar(select(Role).where(Role.name == role))
        assert user is not None and target_role is not None
        user.role_id = target_role.id
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def _invoke(
    client: AsyncClient,
    headers: dict[str, str],
    name: str,
    arguments: dict[str, object],
    key: str,
    **extra,
):
    return await client.post(
        f"/api/v1/tools/{name}/execute",
        headers=headers,
        json={
            "arguments": arguments,
            "idempotency_key": key,
            **extra,
        },
    )


async def test_lookup_privacy_failures_and_redacted_audit(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    employee = await _account(
        client,
        session_factory,
        name="Tool Employee",
        email="tool-employee@example.com",
        role=RoleName.EMPLOYEE,
    )
    support = await _account(
        client,
        session_factory,
        name="Tool Support",
        email="tool-support@example.com",
        role=RoleName.SUPPORT_AGENT,
    )

    definitions = await client.get("/api/v1/tools", headers=employee)
    assert definitions.status_code == 200
    assert "get_order_status" in {item["name"] for item in definitions.json()}

    order = await _invoke(
        client,
        employee,
        "get_order_status",
        {"order_id": "ORD-1024"},
        "lookup-order-001",
        workflow_id="workflow-tool-lookup",
    )
    assert order.json()["status"] == "completed"
    assert order.json()["result"]["status"] == "DELAYED"

    malformed = await _invoke(
        client,
        employee,
        "get_order_status",
        {"order_id": "bad-id"},
        "lookup-order-002",
    )
    assert malformed.json()["status"] == "failed"
    assert malformed.json()["error_code"] == "tool_arguments_invalid"

    missing = await _invoke(
        client,
        employee,
        "get_order_status",
        {"order_id": "ORD-9999"},
        "lookup-order-003",
    )
    assert missing.json()["error_code"] == "order_not_found"

    forbidden = await _invoke(
        client,
        employee,
        "get_customer_details",
        {"customer_id": "CUS-1001", "include_contact": True},
        "lookup-customer-001",
    )
    assert forbidden.json()["error_code"] == "forbidden_personal_data"

    allowed = await _invoke(
        client,
        support,
        "get_customer_details",
        {"customer_id": "CUS-1001", "include_contact": True},
        "lookup-customer-002",
    )
    assert allowed.json()["result"]["contact_email"] == "alpha@example.invalid"
    history = await client.get("/api/v1/tools/executions/history", headers=support)
    contact_audit = next(
        item for item in history.json()["items"] if item["id"] == allowed.json()["id"]
    )
    assert contact_audit["result"]["contact_email"] == "[REDACTED]"
    assert contact_audit["result"]["contact_phone"] == "[REDACTED]"

    monkeypatch.setattr(
        "app.tools.business.SIMULATED_SERVICES_AVAILABLE",
        False,
    )
    unavailable = await _invoke(
        client,
        employee,
        "get_order_status",
        {"order_id": "ORD-1024"},
        "lookup-order-004",
    )
    assert unavailable.json()["error_code"] == "business_service_unavailable"


async def test_governed_web_search_is_bounded_and_audited(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    employee = await _account(
        client,
        session_factory,
        name="Web Researcher",
        email="web-researcher@example.com",
        role=RoleName.EMPLOYEE,
    )
    settings = get_settings().model_copy(
        update={
            "tavily_api_key": SecretStr("test-tavily-key"),
            "tavily_max_results": 2,
        }
    )
    monkeypatch.setattr("app.tools.web_search.get_settings", lambda: settings)

    async def fake_search(**_kwargs):
        return {
            "results": [
                {
                    "title": "Public source one",
                    "url": "https://example.com/one",
                    "content": "First bounded public result.",
                    "score": 0.9,
                },
                {
                    "title": "Public source two",
                    "url": "https://example.com/two",
                    "content": "Second bounded public result.",
                    "score": 0.8,
                },
                {
                    "title": "Excluded by configured limit",
                    "url": "https://example.com/three",
                    "content": "This result must not be retained.",
                    "score": 0.7,
                },
            ]
        }

    monkeypatch.setattr(
        "app.tools.web_search._execute_tavily_search",
        fake_search,
    )
    response = await _invoke(
        client,
        employee,
        "web_search",
        {"query": "current enterprise AI developments", "max_results": 5},
        "web-search-001",
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["result"]["provider"] == "tavily"
    assert len(response.json()["result"]["results"]) == 2
    history = await client.get("/api/v1/tools/executions/history", headers=employee)
    record = next(
        item for item in history.json()["items"] if item["id"] == response.json()["id"]
    )
    assert record["tool_name"] == "web_search"
    assert record["status"] == "completed"


async def test_ticket_idempotency_approval_and_budget_controls(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    creator = await _account(
        client,
        session_factory,
        name="Ticket Creator",
        email="ticket-creator@example.com",
        role=RoleName.EMPLOYEE,
    )
    reviewer = await _account(
        client,
        session_factory,
        name="Ticket Reviewer",
        email="ticket-reviewer@example.com",
        role=RoleName.MANAGER,
    )
    low_payload = {
        "issue": "Customer reports a delayed delivery requiring investigation.",
        "priority": "NORMAL",
        "customer_id": "CUS-1001",
    }
    created = await _invoke(
        client,
        creator,
        "create_support_ticket",
        low_payload,
        "ticket-normal-001",
    )
    replayed = await _invoke(
        client,
        creator,
        "create_support_ticket",
        low_payload,
        "ticket-normal-001",
    )
    assert created.json()["status"] == "completed"
    assert replayed.json()["replayed"] is True
    assert replayed.json()["result"]["ticket_id"] == created.json()["result"]["ticket_id"]

    high = await _invoke(
        client,
        creator,
        "create_support_ticket",
        {**low_payload, "priority": "HIGH"},
        "ticket-high-001",
    )
    assert high.json()["status"] == "awaiting_approval"
    resumed = await client.post(
        f"/api/v1/tools/executions/{high.json()['id']}/resume",
        headers=reviewer,
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "completed"

    blocked = await _invoke(
        client,
        creator,
        "get_order_status",
        {"order_id": "ORD-1024"},
        "budget-block-001",
        remaining_tool_calls=0,
    )
    recursive = await _invoke(
        client,
        creator,
        "get_order_status",
        {"order_id": "ORD-1024"},
        "recursion-block-001",
        recursion_depth=3,
    )
    assert blocked.json()["error_code"] == "tool_budget_exhausted"
    assert recursive.json()["error_code"] == "tool_recursion_blocked"

    async with session_factory() as session:
        ticket_count = await session.scalar(
            select(func.count()).select_from(SupportTicket)
        )
    assert ticket_count == 2


async def test_grounded_policy_and_immutable_email_draft(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
    tmp_path: Path,
) -> None:
    storage = LocalDocumentStorage(str(tmp_path / "documents"))
    monkeypatch.setattr("app.api.v1.documents.LocalDocumentStorage", lambda: storage)
    creator = await _account(
        client,
        session_factory,
        name="Draft Creator",
        email="draft-creator@example.com",
        role=RoleName.MANAGER,
    )
    reviewer = await _account(
        client,
        session_factory,
        name="Draft Reviewer",
        email="draft-reviewer@example.com",
        role=RoleName.SUPPORT_AGENT,
    )
    collection = await client.post(
        "/api/v1/documents/collections",
        headers=creator,
        json={"name": "Tool policy", "description": "Policy tool evidence"},
    )
    uploaded = await client.post(
        "/api/v1/documents/upload",
        headers=creator,
        data={"collection_id": collection.json()["id"]},
        files={
            "files": (
                "delivery-policy.md",
                b"Orders delayed over seven days qualify for a refund.",
                "text/markdown",
            )
        },
    )
    document_id = uploaded.json()["results"][0]["document"]["id"]
    await client.post(f"/api/v1/documents/{document_id}/process", headers=creator)

    policy = await _invoke(
        client,
        creator,
        "search_company_policy",
        {
            "question": "When does a delayed order qualify for a refund?",
            "document_ids": [document_id],
        },
        "policy-search-001",
    )
    assert policy.json()["status"] == "completed"
    assert policy.json()["result"]["outcome"] == "answered"
    assert policy.json()["result"]["citations"][0]["document_id"] == document_id

    attempted_send = await _invoke(
        client,
        creator,
        "draft_customer_email",
        {
            "customer_id": "CUS-1001",
            "subject": "Refund update",
            "grounding_references": [{"reference_id": "E1", "fact": "Refund approved."}],
            "action": "send",
        },
        "draft-email-invalid",
    )
    assert attempted_send.json()["error_code"] == "tool_arguments_invalid"

    drafted = await _invoke(
        client,
        creator,
        "draft_customer_email",
        {
            "customer_id": "CUS-1001",
            "subject": "Refund update",
            "grounding_references": [
                {
                    "reference_id": f"tool:{policy.json()['id']}",
                    "fact": policy.json()["result"]["answer"],
                }
            ],
        },
        "draft-email-001",
    )
    assert drafted.json()["result"]["status"] == "DRAFT"
    draft_id = drafted.json()["result"]["draft_id"]
    ready_request = await _invoke(
        client,
        creator,
        "mark_email_draft_ready",
        {"draft_id": draft_id},
        "draft-ready-001",
    )
    assert ready_request.json()["status"] == "awaiting_approval"
    ready = await client.post(
        f"/api/v1/tools/executions/{ready_request.json()['id']}/resume",
        headers=reviewer,
    )
    assert ready.json()["result"] == {
        "draft_id": draft_id,
        "status": "READY_FOR_MANUAL_DELIVERY",
        "sent": False,
    }

    async with session_factory() as session:
        draft = await session.get(EmailDraft, draft_id)
        revisions = (
            await session.scalars(
                select(EmailDraftRevision).where(
                    EmailDraftRevision.draft_id == draft_id
                )
            )
        ).all()
    assert draft is not None and draft.status == "READY_FOR_MANUAL_DELIVERY"
    assert len(revisions) == 1
    assert revisions[0].body == policy.json()["result"]["answer"]


async def test_registry_rejects_duplicates_and_audits_timeout_and_cancellation(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    class EmptyInput(BaseModel):
        pass

    class EmptyOutput(BaseModel):
        ok: bool

    async def slow_handler(context, arguments):
        await asyncio.sleep(10)
        return EmptyOutput(ok=True)

    definition = ToolDefinition(
        name="slow_test_tool",
        description="A controlled slow test tool.",
        version="1.0.0",
        input_model=EmptyInput,
        output_model=EmptyOutput,
        handler=slow_handler,
        permissions=frozenset({PermissionCode.TOOL_EXECUTE}),
        side_effect=SideEffectClass.READ,
        timeout_seconds=0.01,
        approval_policy=ApprovalPolicy.NEVER,
    )
    try:
        ToolRegistry([definition, definition])
    except ValueError as error:
        assert "Duplicate tool name" in str(error)
    else:
        raise AssertionError("Duplicate tool names must fail registry construction.")

    registry = ToolRegistry([definition])
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "missing@example.com"))
        if user is None:
            role = await session.scalar(select(Role).where(Role.name == RoleName.EMPLOYEE))
            assert role is not None
            user = User(
                full_name="Timeout User",
                email="timeout-tools@example.com",
                password_hash="not-used",
                is_active=True,
                role=role,
            )
            session.add(user)
            await session.commit()
        timed_out = await invoke_tool(
            session,
            registry=registry,
            tool_name=definition.name,
            raw_arguments={},
            user=user,
            idempotency_key="timeout-tool-001",
            workflow_id=None,
            conversation_id=None,
            remaining_tool_calls=1,
            recursion_depth=0,
        )
        assert timed_out.status == "timed_out"
        await session.refresh(user)

        task = asyncio.create_task(
            invoke_tool(
                session,
                registry=ToolRegistry(
                    [
                        ToolDefinition(
                            **{
                                **definition.__dict__,
                                "name": "cancel_test_tool",
                                "timeout_seconds": 30,
                            }
                        )
                    ]
                ),
                tool_name="cancel_test_tool",
                raw_arguments={},
                user=user,
                idempotency_key="cancel-tool-001",
                workflow_id=None,
                conversation_id=None,
                remaining_tool_calls=1,
                recursion_depth=0,
            )
        )
        await asyncio.sleep(0.01)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        cancelled = await session.scalar(
            select(ToolExecution).where(
                ToolExecution.tool_name == "cancel_test_tool"
            )
        )
        assert cancelled is not None
        assert cancelled.error_code == "tool_cancelled"
