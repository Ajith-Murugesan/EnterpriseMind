from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.permissions import RoleName
from app.db.models import AgentExecution, Role, ToolExecution, User
from app.schemas.agents import AgentExecutionStart
from app.services.agents import create_agent_execution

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


async def test_complaint_workflow_is_durable_bounded_and_inspectable(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers, user_id = await _account(
        client,
        session_factory,
        name="Workflow Support",
        email="workflow-support@example.com",
        role=RoleName.SUPPORT_AGENT,
    )
    started = await client.post(
        "/api/v1/agents/executions",
        headers=headers,
        json={
            "request": (
                "Investigate the delayed order complaint for ORD-1024, check the "
                "applicable refund policy, and prepare a resolution report."
            ),
            "workflow_type": "complaint_investigation",
            "priority": "high",
        },
    )
    assert started.status_code == 201
    execution_id = started.json()["id"]

    detail = await client.get(
        f"/api/v1/agents/executions/{execution_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["status"] == "completed"
    assert payload["intent"] == "complaint_investigation"
    assert payload["route"] == [
        "operations",
        "knowledge",
        "analysis",
        "report",
        "final",
    ]
    assert [item["node"] for item in payload["checkpoints"]] == [
        "supervisor",
        "operations",
        "knowledge",
        "analysis",
        "report",
        "final",
    ]
    assert payload["state"]["requester_user_id"] == user_id
    assert payload["final_output"]["outputs"]["analysis"]["missing_information"] == [
        "applicable policy evidence"
    ]

    async with session_factory() as session:
        tool_execution = await session.scalar(
            select(ToolExecution).where(ToolExecution.workflow_id == execution_id)
        )
        assert tool_execution is not None
        assert tool_execution.tool_name == "get_order_status"
        assert tool_execution.status == "completed"


async def test_execution_visibility_and_manager_monitoring(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    owner_headers, _ = await _account(
        client,
        session_factory,
        name="Workflow Owner",
        email="workflow-owner@example.com",
        role=RoleName.EMPLOYEE,
    )
    other_headers, _ = await _account(
        client,
        session_factory,
        name="Workflow Other",
        email="workflow-other@example.com",
        role=RoleName.EMPLOYEE,
    )
    manager_headers, _ = await _account(
        client,
        session_factory,
        name="Workflow Manager",
        email="workflow-manager@example.com",
        role=RoleName.MANAGER,
    )
    started = await client.post(
        "/api/v1/agents/executions",
        headers=owner_headers,
        json={"request": "Check the current status for order ORD-2048."},
    )
    execution_id = started.json()["id"]

    hidden = await client.get(
        f"/api/v1/agents/executions/{execution_id}",
        headers=other_headers,
    )
    assert hidden.status_code == 404
    manager_detail = await client.get(
        f"/api/v1/agents/executions/{execution_id}",
        headers=manager_headers,
    )
    assert manager_detail.status_code == 200
    manager_list = await client.get(
        "/api/v1/agents/executions",
        headers=manager_headers,
    )
    assert execution_id in {item["id"] for item in manager_list.json()["items"]}


async def test_research_workflow_uses_governed_web_search(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    headers, _ = await _account(
        client,
        session_factory,
        name="Workflow Researcher",
        email="workflow-researcher@example.com",
        role=RoleName.EMPLOYEE,
    )
    settings = get_settings().model_copy(
        update={"tavily_api_key": SecretStr("test-tavily-key")}
    )
    monkeypatch.setattr("app.tools.web_search.get_settings", lambda: settings)

    async def fake_search(**_kwargs):
        return {
            "results": [
                {
                    "title": "Current public source",
                    "url": "https://example.com/research",
                    "content": "A bounded public research result.",
                    "score": 0.95,
                }
            ]
        }

    monkeypatch.setattr(
        "app.tools.web_search._execute_tavily_search",
        fake_search,
    )
    started = await client.post(
        "/api/v1/agents/executions",
        headers=headers,
        json={"request": "Research the current enterprise AI market and prepare a report."},
    )
    assert started.status_code == 201
    detail = await client.get(
        f"/api/v1/agents/executions/{started.json()['id']}",
        headers=headers,
    )

    assert detail.json()["status"] == "completed"
    research = detail.json()["state"]["outputs"]["research"]
    assert research["source_policy"] == "public_web_untrusted"
    assert research["sources"][0]["url"] == "https://example.com/research"
    assert detail.json()["state"]["outputs"]["analysis"]["missing_information"] == []
    assert (
        detail.json()["final_output"]["response"]
        == "Use the cited public web sources to prepare the research summary."
    )
    async with session_factory() as session:
        tool_execution = await session.scalar(
            select(ToolExecution).where(
                ToolExecution.workflow_id == started.json()["id"],
                ToolExecution.tool_name == "web_search",
            )
        )
    assert tool_execution is not None
    assert tool_execution.status == "completed"


async def test_cancellation_is_idempotent_and_preserves_state(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers, user_id = await _account(
        client,
        session_factory,
        name="Workflow Canceller",
        email="workflow-cancel@example.com",
        role=RoleName.EMPLOYEE,
    )
    async with session_factory() as session:
        user = await session.get(User, user_id)
        assert user is not None
        execution = await create_agent_execution(
            session,
            user=user,
            payload=AgentExecutionStart(
                request="Prepare a bounded analysis report for this operational request."
            ),
        )
        execution_id = execution.id

    first = await client.post(
        f"/api/v1/agents/executions/{execution_id}/cancel",
        headers=headers,
    )
    second = await client.post(
        f"/api/v1/agents/executions/{execution_id}/cancel",
        headers=headers,
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["status"] == second.json()["status"] == "cancelled"
    assert second.json()["state"]["request"]

    async with session_factory() as session:
        execution = await session.get(AgentExecution, execution_id)
        assert execution is not None
        assert execution.cancel_requested is True
        assert execution.completed_at is not None


async def test_failed_execution_can_resume_from_persisted_state(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers, user_id = await _account(
        client,
        session_factory,
        name="Workflow Resume",
        email="workflow-resume@example.com",
        role=RoleName.EMPLOYEE,
    )
    async with session_factory() as session:
        user = await session.get(User, user_id)
        assert user is not None
        execution = await create_agent_execution(
            session,
            user=user,
            payload=AgentExecutionStart(
                request="Check the current status for order ORD-1024."
            ),
        )
        execution.status = "failed"
        execution.error_code = "transient_test_failure"
        await session.commit()
        execution_id = execution.id

    resumed = await client.post(
        f"/api/v1/agents/executions/{execution_id}/resume",
        headers=headers,
    )
    assert resumed.status_code == 200
    detail = await client.get(
        f"/api/v1/agents/executions/{execution_id}",
        headers=headers,
    )
    assert detail.json()["status"] == "completed"
    assert detail.json()["state"]["tool_calls"] == 1
