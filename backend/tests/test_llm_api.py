from httpx import AsyncClient
from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.permissions import RoleName
from app.core.security import hash_password
from app.db.models import Role, User


async def _admin_headers(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, str]:
    async with session_factory() as session:
        role = await session.scalar(select(Role).where(Role.name == RoleName.ADMIN))
        assert role is not None
        session.add(
            User(
                full_name="Platform Admin",
                email="admin@example.com",
                password_hash=hash_password("Secure!Password1"),
                is_active=True,
                role=role,
            )
        )
        await session.commit()

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "Secure!Password1"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_admin_manages_configuration_and_prompt_versions(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: MonkeyPatch,
) -> None:
    settings_without_groq_key = get_settings().model_copy(update={"groq_api_key": None})
    monkeypatch.setattr(
        "app.services.llm.get_settings",
        lambda: settings_without_groq_key,
    )
    headers = await _admin_headers(client, session_factory)

    configuration = await client.get("/api/v1/llm/config", headers=headers)
    assert configuration.status_code == 200
    assert configuration.json()["default_model"] == "fake-enterprise-model"

    unavailable = await client.put(
        "/api/v1/llm/config",
        headers=headers,
        json={
            "provider": "groq",
            "default_model": "llama-model",
            "allowed_models": ["llama-model"],
            "temperature": 0.1,
            "max_tokens": 2048,
            "timeout_seconds": 30,
            "max_retries": 2,
        },
    )
    assert unavailable.status_code == 422
    assert unavailable.json()["code"] == "provider_configuration_invalid"

    first = await client.post(
        "/api/v1/llm/prompts/brief/versions",
        headers=headers,
        json={
            "template": "Summarize: {content}",
            "required_variables": ["content"],
            "activate": True,
        },
    )
    assert first.status_code == 201
    assert first.json()["version"] == 1
    assert first.json()["is_active"] is True

    second = await client.post(
        "/api/v1/llm/prompts/brief/versions",
        headers=headers,
        json={
            "template": "Create a concise summary: {content}",
            "required_variables": ["content"],
            "activate": True,
        },
    )
    assert second.status_code == 201
    assert second.json()["version"] == 2

    rendered = await client.post(
        "/api/v1/llm/prompts/brief/render",
        headers=headers,
        json={"environment": "development", "variables": {"content": "Evidence"}},
    )
    assert rendered.status_code == 200
    assert rendered.json()["content"] == "Create a concise summary: Evidence"


async def test_completion_records_trace_and_effective_prompt_version(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    headers = await _admin_headers(client, session_factory)
    created = await client.post(
        "/api/v1/llm/prompts/test/versions",
        headers=headers,
        json={
            "template": "Policy: {policy}",
            "required_variables": ["policy"],
            "activate": True,
        },
    )
    assert created.status_code == 201

    response = await client.post(
        "/api/v1/llm/completions",
        headers=headers,
        json={
            "messages": [{"role": "user", "content": "What is the policy?"}],
            "prompt_name": "test",
            "prompt_variables": {"policy": "Use approved evidence"},
        },
    )

    assert response.status_code == 200
    assert response.json()["trace_id"]
    assert response.json()["completion"]["model"] == "fake-enterprise-model"
    assert response.json()["completion"]["content"].startswith("Deterministic response")
