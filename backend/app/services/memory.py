import json
import logging
from functools import lru_cache
from typing import Protocol

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)
KEY_PREFIX = "enterprisemind:v1"


class RedisMemoryClient(Protocol):
    async def rpush(self, name: str, *values: str) -> int: ...

    async def ltrim(self, name: str, start: int, end: int) -> bool: ...

    async def lrange(self, name: str, start: int, end: int) -> list[bytes | str]: ...

    async def expire(self, name: str, time: int) -> bool: ...

    async def set(self, name: str, value: str, *, ex: int) -> bool | None: ...

    async def get(self, name: str) -> bytes | str | None: ...

    async def delete(self, *names: str) -> int: ...


class ShortTermMemoryRepository:
    def __init__(self, client: RedisMemoryClient) -> None:
        self.client = client

    async def append_recent_message(
        self,
        *,
        user_id: str,
        conversation_id: str,
        sequence: int,
        role: str,
        content: str,
    ) -> bool:
        settings = get_settings()
        key = self.conversation_key(user_id, conversation_id)
        value = json.dumps(
            {"sequence": sequence, "role": role, "content": content},
            separators=(",", ":"),
        )
        try:
            await self.client.rpush(key, value)
            await self.client.ltrim(key, -settings.memory_recent_message_limit, -1)
            await self.client.expire(key, settings.memory_recent_message_ttl_seconds)
            return True
        except (RedisError, OSError):
            logger.warning("short_term_memory_write_unavailable", exc_info=True)
            return False

    async def get_recent_messages(
        self,
        *,
        user_id: str,
        conversation_id: str,
    ) -> list[dict[str, object]] | None:
        key = self.conversation_key(user_id, conversation_id)
        try:
            values = await self.client.lrange(key, 0, -1)
            return [
                json.loads(value.decode() if isinstance(value, bytes) else value)
                for value in values
            ]
        except (RedisError, OSError, UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("short_term_memory_read_unavailable", exc_info=True)
            return None

    async def replace_recent_messages(
        self,
        *,
        user_id: str,
        conversation_id: str,
        messages: list[dict[str, object]],
    ) -> bool:
        key = self.conversation_key(user_id, conversation_id)
        settings = get_settings()
        try:
            await self.client.delete(key)
            if messages:
                await self.client.rpush(
                    key,
                    *[
                        json.dumps(message, separators=(",", ":"))
                        for message in messages[-settings.memory_recent_message_limit :]
                    ],
                )
                await self.client.expire(key, settings.memory_recent_message_ttl_seconds)
            return True
        except (RedisError, OSError):
            logger.warning("short_term_memory_refresh_unavailable", exc_info=True)
            return False

    async def set_workflow_state(
        self,
        *,
        user_id: str,
        workflow_id: str,
        state: dict[str, object],
    ) -> bool:
        settings = get_settings()
        try:
            await self.client.set(
                self.workflow_state_key(user_id, workflow_id),
                json.dumps(state, separators=(",", ":")),
                ex=settings.memory_workflow_state_ttl_seconds,
            )
            tool_results = state.get("tool_results")
            if isinstance(tool_results, list):
                await self.client.set(
                    self.workflow_tools_key(user_id, workflow_id),
                    json.dumps(tool_results, separators=(",", ":")),
                    ex=settings.memory_tool_result_ttl_seconds,
                )
            return True
        except (RedisError, OSError, TypeError):
            logger.warning("workflow_memory_write_unavailable", exc_info=True)
            return False

    async def invalidate_conversation(self, *, user_id: str, conversation_id: str) -> None:
        try:
            await self.client.delete(self.conversation_key(user_id, conversation_id))
        except (RedisError, OSError):
            logger.warning("conversation_memory_invalidation_unavailable", exc_info=True)

    @staticmethod
    def conversation_key(user_id: str, conversation_id: str) -> str:
        return f"{KEY_PREFIX}:conversation:{user_id}:{conversation_id}:recent"

    @staticmethod
    def workflow_state_key(user_id: str, workflow_id: str) -> str:
        return f"{KEY_PREFIX}:workflow:{user_id}:{workflow_id}:state"

    @staticmethod
    def workflow_tools_key(user_id: str, workflow_id: str) -> str:
        return f"{KEY_PREFIX}:workflow:{user_id}:{workflow_id}:tools"


@lru_cache
def get_memory_repository() -> ShortTermMemoryRepository:
    client = Redis.from_url(
        get_settings().redis_url,
        decode_responses=False,
        socket_connect_timeout=0.25,
        socket_timeout=0.25,
    )
    return ShortTermMemoryRepository(client)
