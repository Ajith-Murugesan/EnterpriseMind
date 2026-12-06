from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_liveness_returns_request_context() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/v1/health/live",
            headers={"X-Request-ID": "test-request-id"},
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "test-request-id"
    assert response.json() == {
        "status": "ok",
        "service": "EnterpriseMind API",
        "version": "0.1.0",
        "request_id": "test-request-id",
        "components": {"api": {"status": "ok", "detail": None}},
    }


async def test_readiness_returns_api_component() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["components"]["api"]["status"] == "ok"
    assert payload["request_id"]
