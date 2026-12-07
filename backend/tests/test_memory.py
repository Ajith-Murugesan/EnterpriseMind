from collections import defaultdict

from httpx import AsyncClient
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.permissions import RoleName
from app.db.models import MemoryCleanupRun, Role, User, UserMemoryPreference
from app.services.memory import ShortTermMemoryRepository

PASSWORD = "Secure!Password1"


class FakeRedis:
    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = defaultdict(list)
        self.values: dict[str, str] = {}
        self.expiries: dict[str, int] = {}

    async def rpush(self, name: str, *values: str) -> int:
        self.lists[name].extend(values)
        return len(self.lists[name])

    async def ltrim(self, name: str, start: int, end: int) -> bool:
        values = self.lists[name]
        normalized_start = len(values) + start if start < 0 else start
        normalized_end = len(values) + end if end < 0 else end
        self.lists[name] = values[max(0, normalized_start) : normalized_end + 1]
        return True

    async def lrange(self, name: str, start: int, end: int) -> list[str]:
        values = self.lists[name]
        return values[start:] if end == -1 else values[start : end + 1]

    async def expire(self, name: str, time: int) -> bool:
        self.expiries[name] = time
        return True

    async def set(self, name: str, value: str, *, ex: int) -> bool:
        self.values[name] = value
        self.expiries[name] = ex
        return True

    async def get(self, name: str) -> str | None:
        return self.values.get(name)

    async def delete(self, *names: str) -> int:
        removed = 0
        for name in names:
            removed += int(name in self.lists or name in self.values)
            self.lists.pop(name, None)
            self.values.pop(name, None)
        return removed


class UnavailableRedis(FakeRedis):
    async def lrange(self, name: str, start: int, end: int) -> list[str]:
        raise RedisError("unavailable")

    async def rpush(self, name: str, *values: str) -> int:
        raise RedisError("unavailable")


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


async def test_short_term_memory_is_bounded_namespaced_and_degrades_safely(
    monkeypatch,
) -> None:
    fake = FakeRedis()
    repository = ShortTermMemoryRepository(fake)
    monkeypatch.setattr(
        "app.services.memory.get_settings",
        lambda: type(
            "MemorySettings",
            (),
            {
                "memory_recent_message_limit": 2,
                "memory_recent_message_ttl_seconds": 60,
                "memory_workflow_state_ttl_seconds": 30,
                "memory_tool_result_ttl_seconds": 20,
            },
        )(),
    )
    for sequence in range(1, 4):
        assert await repository.append_recent_message(
            user_id="user-a",
            conversation_id="conversation-a",
            sequence=sequence,
            role="user",
            content=f"Message {sequence}",
        )
    await repository.append_recent_message(
        user_id="user-b",
        conversation_id="conversation-a",
        sequence=1,
        role="user",
        content="Other user",
    )
    user_a = await repository.get_recent_messages(
        user_id="user-a",
        conversation_id="conversation-a",
    )
    user_b = await repository.get_recent_messages(
        user_id="user-b",
        conversation_id="conversation-a",
    )
    assert [item["sequence"] for item in user_a or []] == [2, 3]
    assert [item["content"] for item in user_b or []] == ["Other user"]
    assert repository.conversation_key("user-a", "conversation-a") != (
        repository.conversation_key("user-b", "conversation-a")
    )
    assert fake.expiries[repository.conversation_key("user-a", "conversation-a")] == 60

    unavailable = ShortTermMemoryRepository(UnavailableRedis())
    assert await unavailable.get_recent_messages(
        user_id="user-a",
        conversation_id="conversation-a",
    ) is None
    assert not await unavailable.append_recent_message(
        user_id="user-a",
        conversation_id="conversation-a",
        sequence=4,
        role="user",
        content="Fallback to PostgreSQL",
    )


async def test_explicit_preferences_are_isolated_and_deletable(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    first, first_id = await _account(
        client,
        session_factory,
        name="Memory One",
        email="memory-one@example.com",
        role=RoleName.EMPLOYEE,
    )
    second, _ = await _account(
        client,
        session_factory,
        name="Memory Two",
        email="memory-two@example.com",
        role=RoleName.EMPLOYEE,
    )
    saved = await client.put(
        "/api/v1/memory/preferences/response_style",
        headers=first,
        json={"value": "Concise with evidence links."},
    )
    assert saved.status_code == 200
    assert saved.json()["source"] == "explicit"
    assert (await client.get("/api/v1/memory/preferences", headers=second)).json() == {
        "items": []
    }
    removed = await client.delete(
        "/api/v1/memory/preferences/response_style",
        headers=first,
    )
    assert removed.status_code == 204
    async with session_factory() as session:
        assert (
            await session.scalar(
                select(func.count())
                .select_from(UserMemoryPreference)
                .where(UserMemoryPreference.user_id == first_id)
            )
        ) == 0


async def test_retention_cleanup_is_admin_only_observable_and_idempotent(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    admin, _ = await _account(
        client,
        session_factory,
        name="Memory Admin",
        email="memory-admin@example.com",
        role=RoleName.ADMIN,
    )
    employee, _ = await _account(
        client,
        session_factory,
        name="Memory Employee",
        email="memory-employee@example.com",
        role=RoleName.EMPLOYEE,
    )
    assert (await client.get("/api/v1/memory/retention", headers=employee)).status_code == 403
    policy = await client.get("/api/v1/memory/retention", headers=admin)
    assert policy.status_code == 200
    assert policy.json()["approval_records"] == "preserved"

    first = await client.post(
        "/api/v1/memory/cleanup",
        headers=admin,
        json={"dry_run": False},
    )
    second = await client.post(
        "/api/v1/memory/cleanup",
        headers=admin,
        json={"dry_run": False},
    )
    assert first.status_code == second.status_code == 200
    assert first.json()["counts"] == second.json()["counts"]
    assert all(value == 0 for value in second.json()["counts"].values())
    async with session_factory() as session:
        assert (
            await session.scalar(
                select(func.count()).select_from(MemoryCleanupRun)
            )
        ) == 2
