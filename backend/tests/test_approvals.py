from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.permissions import RoleName
from app.db.models import ApprovalRequest, Role, SupportTicket, ToolExecution, User

PASSWORD = "Secure!Password1"


async def _account(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    name: str,
    email: str,
    role: RoleName,
) -> tuple[dict[str, str], str]:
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
        user_id = user.id
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


async def _high_ticket(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    key: str,
):
    return await client.post(
        "/api/v1/tools/create_support_ticket/execute",
        headers=headers,
        json={
            "arguments": {
                "issue": "Customer reports an urgent delivery failure requiring investigation.",
                "priority": "HIGH",
                "customer_id": "CUS-1001",
            },
            "idempotency_key": key,
        },
    )


async def test_approval_executes_exact_action_once_with_immutable_history(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    creator, _ = await _account(
        client,
        session_factory,
        name="Approval Creator",
        email="approval-creator@example.com",
        role=RoleName.SUPPORT_AGENT,
    )
    reviewer, reviewer_id = await _account(
        client,
        session_factory,
        name="Approval Reviewer",
        email="approval-reviewer@example.com",
        role=RoleName.MANAGER,
    )
    paused = await _high_ticket(client, creator, key="approval-ticket-001")
    assert paused.status_code == 200
    assert paused.json()["status"] == "awaiting_approval"

    pending = await client.get("/api/v1/approvals", headers=reviewer)
    assert pending.status_code == 200
    approval = pending.json()["items"][0]
    detail = await client.get(
        f"/api/v1/approvals/{approval['id']}",
        headers=reviewer,
    )
    assert detail.json()["sanitized_payload"]["priority"] == "HIGH"
    assert {event["event_type"] for event in detail.json()["events"]} == {
        "requested",
        "viewed",
    }

    self_approval = await client.post(
        f"/api/v1/approvals/{approval['id']}/approve",
        headers=creator,
        json={"comment": "I should not approve this.", "expected_version": 1},
    )
    assert self_approval.status_code == 409
    assert self_approval.json()["code"] == "self_approval_forbidden"

    approved = await client.post(
        f"/api/v1/approvals/{approval['id']}/approve",
        headers=reviewer,
        json={"comment": "Verified and approved.", "expected_version": 1},
    )
    assert approved.status_code == 200
    result = approved.json()["approval"]
    assert result["status"] == "executed"
    assert result["decision_by_user_id"] == reviewer_id
    assert result["decision_comment"] == "Verified and approved."
    assert [event["event_type"] for event in result["events"]][-2:] == [
        "approved",
        "executed",
    ]

    repeated = await client.post(
        f"/api/v1/approvals/{approval['id']}/approve",
        headers=reviewer,
        json={"expected_version": result["version"]},
    )
    assert repeated.status_code == 409
    async with session_factory() as session:
        assert (
            await session.scalar(select(func.count()).select_from(SupportTicket))
        ) == 1


async def test_rejection_expiry_and_payload_integrity_are_enforced(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    creator, _ = await _account(
        client,
        session_factory,
        name="Decision Creator",
        email="decision-creator@example.com",
        role=RoleName.EMPLOYEE,
    )
    reviewer, _ = await _account(
        client,
        session_factory,
        name="Decision Reviewer",
        email="decision-reviewer@example.com",
        role=RoleName.MANAGER,
    )

    rejected_tool = await _high_ticket(client, creator, key="approval-reject-001")
    pending = await client.get("/api/v1/approvals", headers=reviewer)
    rejected_approval = pending.json()["items"][0]
    rejected = await client.post(
        f"/api/v1/approvals/{rejected_approval['id']}/reject",
        headers=reviewer,
        json={"comment": "Insufficient justification.", "expected_version": 1},
    )
    assert rejected.json()["approval"]["status"] == "rejected"
    async with session_factory() as session:
        tool = await session.get(ToolExecution, rejected_tool.json()["id"])
        assert tool is not None
        assert tool.status == "blocked"
        assert tool.error_code == "approval_rejected"

    expiring_tool = await _high_ticket(client, creator, key="approval-expire-001")
    pending = await client.get("/api/v1/approvals", headers=reviewer)
    expiring = next(
        item
        for item in pending.json()["items"]
        if item["action_type"] == "create_support_ticket"
    )
    async with session_factory() as session:
        record = await session.get(ApprovalRequest, expiring["id"])
        assert record is not None
        record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
    refreshed = await client.get("/api/v1/approvals", headers=reviewer)
    assert expiring["id"] not in {item["id"] for item in refreshed.json()["items"]}
    history = await client.get("/api/v1/approvals?scope=history", headers=reviewer)
    assert any(
        item["id"] == expiring["id"] and item["status"] == "expired"
        for item in history.json()["items"]
    )
    async with session_factory() as session:
        tool = await session.get(ToolExecution, expiring_tool.json()["id"])
        assert tool is not None and tool.error_code == "approval_expired"

    changed_tool = await _high_ticket(client, creator, key="approval-changed-001")
    pending = await client.get("/api/v1/approvals", headers=reviewer)
    changed = pending.json()["items"][0]
    async with session_factory() as session:
        tool = await session.get(ToolExecution, changed_tool.json()["id"])
        assert tool is not None
        tool.sanitized_arguments = {
            **tool.sanitized_arguments,
            "priority": "URGENT",
        }
        await session.commit()
    changed_response = await client.post(
        f"/api/v1/approvals/{changed['id']}/approve",
        headers=reviewer,
        json={"expected_version": changed["version"]},
    )
    assert changed_response.status_code == 409
    assert changed_response.json()["code"] == "approved_payload_changed"


async def test_approval_resumes_paused_agent_from_checkpoint(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    creator, _ = await _account(
        client,
        session_factory,
        name="Workflow Approval Creator",
        email="workflow-approval-creator@example.com",
        role=RoleName.EMPLOYEE,
    )
    reviewer, _ = await _account(
        client,
        session_factory,
        name="Workflow Approval Reviewer",
        email="workflow-approval-reviewer@example.com",
        role=RoleName.MANAGER,
    )
    started = await client.post(
        "/api/v1/agents/executions",
        headers=creator,
        json={
            "request": (
                "Create a high priority support ticket for customer CUS-1001 "
                "after checking delayed order ORD-1024."
            ),
            "workflow_type": "support_ticket",
            "priority": "high",
        },
    )
    workflow_id = started.json()["id"]
    paused = await client.get(
        f"/api/v1/agents/executions/{workflow_id}",
        headers=creator,
    )
    assert paused.json()["status"] == "waiting_approval"
    assert paused.json()["state"]["cursor"] == 1
    assert [item["node"] for item in paused.json()["checkpoints"]] == [
        "supervisor",
        "operations",
    ]

    pending = await client.get("/api/v1/approvals", headers=reviewer)
    approval = pending.json()["items"][0]
    assert approval["workflow_id"] == workflow_id
    approved = await client.post(
        f"/api/v1/approvals/{approval['id']}/approve",
        headers=reviewer,
        json={"comment": "Proceed.", "expected_version": approval["version"]},
    )
    assert approved.status_code == 200
    assert approved.json()["workflow_action"] == "resume"

    completed = await client.get(
        f"/api/v1/agents/executions/{workflow_id}",
        headers=creator,
    )
    assert completed.json()["status"] == "completed"
    assert completed.json()["state"]["cursor"] == 2
    assert completed.json()["state"]["tool_calls"] == 2
    ticket_result = completed.json()["state"]["outputs"]["operations"]["ticket"]
    assert ticket_result["status"] == "completed"
    assert ticket_result["result"]["ticket_id"].startswith("TKT-")
    assert completed.json()["state"]["final_response"].startswith(
        "Support ticket created:"
    )
    assert [item["node"] for item in completed.json()["checkpoints"]] == [
        "supervisor",
        "operations",
        "supervisor",
        "final",
    ]
    async with session_factory() as session:
        assert (
            await session.scalar(select(func.count()).select_from(SupportTicket))
        ) == 1
