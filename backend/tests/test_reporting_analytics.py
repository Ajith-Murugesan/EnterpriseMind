import json

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.permissions import RoleName
from app.db.models import Role, User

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


async def test_overview_is_authenticated_scoped_and_handles_empty_state(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers = await _account(
        client,
        session_factory,
        name="Analytics Employee",
        email="analytics-employee@example.com",
        role=RoleName.EMPLOYEE,
    )
    overview = await client.get("/api/v1/analytics/overview", headers=headers)
    assert overview.status_code == 200
    payload = overview.json()
    assert payload["counts"]["questions"] == 0
    assert payload["counts"]["documents"] == 0
    assert payload["counts"]["agent_executions"] == 0
    assert payload["counts"]["pending_approvals"] == 0
    assert payload["counts"]["reports"] == 0
    assert payload["recent_activity"] == []

    denied = await client.get("/api/v1/analytics/llm-usage", headers=headers)
    assert denied.status_code == 403


async def test_completed_workflow_generates_reusable_immutable_report(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    owner = await _account(
        client,
        session_factory,
        name="Report Owner",
        email="report-owner@example.com",
        role=RoleName.EMPLOYEE,
    )
    other = await _account(
        client,
        session_factory,
        name="Report Other",
        email="report-other@example.com",
        role=RoleName.EMPLOYEE,
    )
    started = await client.post(
        "/api/v1/agents/executions",
        headers=owner,
        json={
            "request": "Investigate order ORD-1024 and prepare a resolution report.",
            "workflow_type": "complaint_investigation",
        },
    )
    assert started.status_code == 201
    execution_id = started.json()["id"]

    generated = await client.post(
        "/api/v1/reports",
        headers=owner,
        json={
            "workflow_id": execution_id,
            "report_type": "investigation",
            "title": "Order resolution report",
        },
    )
    assert generated.status_code == 201
    payload = generated.json()
    report_id = payload["id"]
    assert payload["display_id"].startswith("RPT-")
    assert payload["current_version"] == 1
    assert len(payload["versions"]) == 1
    assert payload["versions"][0]["sections"]
    serialized_sections = json.dumps(payload["versions"][0]["sections"])
    assert "caller_user_id" not in serialized_sections
    assert "workflow_id" not in serialized_sections
    assert payload["versions"][0]["source_state_version"] is not None

    repeated = await client.post(
        "/api/v1/reports",
        headers=owner,
        json={"workflow_id": execution_id},
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == report_id
    assert len(repeated.json()["versions"]) == 1

    hidden = await client.get(f"/api/v1/reports/{report_id}", headers=other)
    assert hidden.status_code == 404
    exported = await client.get(
        f"/api/v1/reports/{report_id}/export",
        headers=owner,
    )
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/json")
    assert exported.json()["version"] == 1


async def test_manager_can_read_operational_analytics_and_csv_exports(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers = await _account(
        client,
        session_factory,
        name="Analytics Manager",
        email="analytics-manager@example.com",
        role=RoleName.MANAGER,
    )
    for endpoint in ("llm-usage", "agents", "rag"):
        response = await client.get(
            f"/api/v1/analytics/{endpoint}?days=30",
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["timezone"] == "UTC"

    exported = await client.get(
        "/api/v1/analytics/export?view=llm&days=30",
        headers=headers,
    )
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert exported.text.startswith("model,requests,completed,failed")
