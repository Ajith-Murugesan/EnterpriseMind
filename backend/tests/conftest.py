from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.permissions import ROLE_PERMISSIONS, PermissionCode
from app.db.base import Base
from app.db.models import ModelConfiguration, Permission, PromptVersion, Role
from app.db.session import get_session
from app.main import app


@pytest_asyncio.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with factory() as session:
        permissions = {
            code: Permission(code=code, description=f"{code} permission") for code in PermissionCode
        }
        session.add_all(permissions.values())
        for role_name, role_permissions in ROLE_PERMISSIONS.items():
            session.add(
                Role(
                    name=role_name,
                    description=f"{role_name} role",
                    permissions=[permissions[code] for code in role_permissions],
                )
            )
        session.add(
            ModelConfiguration(
                provider="fake",
                default_model="fake-enterprise-model",
                allowed_models=["fake-enterprise-model"],
                temperature=0.1,
                max_tokens=2048,
                timeout_seconds=30,
                max_retries=2,
                is_active=True,
                created_by_id=None,
            )
        )
        session.add(
            PromptVersion(
                name="system",
                environment="development",
                version=1,
                template=(
                    "You are EnterpriseMind, a secure enterprise knowledge and operations "
                    "assistant."
                ),
                required_variables=[],
                is_active=True,
                created_by_id=None,
                created_at=datetime.now(UTC),
            )
        )
        await session.commit()

    yield factory
    await engine.dispose()


@pytest_asyncio.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client
    app.dependency_overrides.clear()
