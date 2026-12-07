from httpx import ASGITransport, AsyncClient

from app.api.v1 import health
from app.main import app
from app.schemas.observability import DependencyStatus


async def test_liveness_returns_request_context() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/v1/health/live",
            headers={"X-Request-ID": "test-request-id"},
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "test-request-id"
    assert response.headers["X-Trace-ID"]
    assert response.json() == {
        "status": "ok",
        "service": "EnterpriseMind API",
        "version": "0.1.0",
        "request_id": "test-request-id",
        "components": {"api": {"status": "ok", "detail": None}},
    }


async def test_readiness_returns_dependency_components(monkeypatch) -> None:
    async def healthy_dependencies() -> dict[str, DependencyStatus]:
        return {
            "database": DependencyStatus(status="ok"),
            "redis": DependencyStatus(status="ok"),
            "model_provider": DependencyStatus(status="ok"),
        }

    monkeypatch.setattr(health, "dependency_status", healthy_dependencies)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["components"]["api"]["status"] == "ok"
    assert payload["components"]["database"]["status"] == "ok"
    assert payload["components"]["redis"]["status"] == "ok"
    assert payload["request_id"]


async def test_readiness_reports_optional_redis_as_degraded(monkeypatch) -> None:
    async def degraded_dependencies() -> dict[str, DependencyStatus]:
        return {
            "database": DependencyStatus(status="ok"),
            "redis": DependencyStatus(status="degraded", detail="Fallback active."),
            "model_provider": DependencyStatus(status="ok"),
        }

    monkeypatch.setattr(health, "dependency_status", degraded_dependencies)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["components"]["redis"] == {
        "status": "degraded",
        "detail": "Fallback active.",
    }
