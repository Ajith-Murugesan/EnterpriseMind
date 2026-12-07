import json
import logging
from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logging import JsonLogFormatter, redact_log_value
from app.core.permissions import RoleName
from app.db.models import ModelTrace, Role, User
from app.schemas.observability import DependencyStatus
from app.services import observability

PASSWORD = "Secure!Password1"


async def _admin_headers(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, str]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Observability Admin",
            "email": "observability-admin@example.com",
            "password": PASSWORD,
        },
    )
    assert registered.status_code == 201
    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "observability-admin@example.com")
        )
        role = await session.scalar(select(Role).where(Role.name == RoleName.ADMIN))
        assert user is not None and role is not None
        user.role_id = role.id
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "observability-admin@example.com",
            "password": PASSWORD,
        },
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_observability_api_returns_sanitized_correlated_trace(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
) -> None:
    headers = await _admin_headers(client, session_factory)

    async def healthy_dependencies() -> dict[str, DependencyStatus]:
        return {
            "database": DependencyStatus(status="ok"),
            "redis": DependencyStatus(status="ok"),
            "model_provider": DependencyStatus(status="ok"),
        }

    monkeypatch.setattr(observability, "dependency_status", healthy_dependencies)
    async with session_factory() as session:
        session.add(
            ModelTrace(
                user_id=None,
                trace_id="trace-observability-test",
                request_id="request-observability-test",
                workflow_id=None,
                provider="fake",
                model="fake-enterprise-model",
                prompt_name="evaluation",
                prompt_version=1,
                status="completed",
                effective_settings={"temperature": 0},
                usage={"total_tokens": 12},
                error_code=None,
                created_at=datetime.now(UTC),
                completed_at=datetime.now(UTC),
                duration_ms=5,
            )
        )
        await session.commit()

    overview = await client.get("/api/v1/observability/overview", headers=headers)
    traces = await client.get("/api/v1/observability/traces", headers=headers)
    detail = await client.get(
        "/api/v1/observability/traces/trace-observability-test",
        headers=headers,
    )
    evaluation = await client.get("/api/v1/observability/evaluation", headers=headers)
    metrics = await client.get("/api/v1/observability/metrics", headers=headers)

    assert overview.status_code == 200
    assert overview.json()["dependencies"]["database"]["status"] == "ok"
    assert any(item["trace_id"] == "trace-observability-test" for item in traces.json())
    assert detail.status_code == 200
    assert detail.json()["models"][0]["provider"] == "fake"
    assert "effective_settings" not in detail.json()["models"][0]
    assert "request_id" not in detail.json()["models"][0]
    assert evaluation.status_code == 200
    assert evaluation.json()["passed"] is True
    assert metrics.status_code == 200
    assert "enterprisemind_http_requests_total" in metrics.text


def test_json_logging_redacts_credentials() -> None:
    assert redact_log_value(
        {"api_key": "gsk_sensitive", "nested": ["Bearer private.token"]}
    ) == {"api_key": "[REDACTED]", "nested": ["[REDACTED]"]}
    record = logging.LogRecord(
        "test",
        logging.ERROR,
        __file__,
        1,
        "password=not-for-logs",
        (),
        None,
    )
    record.status_code = 500
    payload = json.loads(JsonLogFormatter().format(record))
    assert payload["message"] == "[REDACTED]"
    assert payload["status_code"] == 500
