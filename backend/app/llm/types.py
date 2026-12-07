from collections.abc import AsyncIterator
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field, model_validator


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ChatMessage(BaseModel):
    role: MessageRole
    content: str
    tool_call_id: str | None = None

    @model_validator(mode="after")
    def validate_tool_call_id(self) -> "ChatMessage":
        if self.role == MessageRole.TOOL and not self.tool_call_id:
            raise ValueError("tool_call_id is required for tool messages")
        return self


class CompletionRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=32768)
    response_format: dict[str, Any] | None = None


class EffectiveModelSettings(BaseModel):
    provider: str
    model: str
    temperature: float
    max_tokens: int
    timeout_seconds: float
    max_retries: int


class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class CompletionResponse(BaseModel):
    content: str
    model: str
    finish_reason: str | None = None
    usage: TokenUsage = Field(default_factory=TokenUsage)
    provider_request_id: str | None = None


class StreamEventType(StrEnum):
    TOKEN = "token"
    COMPLETED = "completed"


class StreamEvent(BaseModel):
    type: StreamEventType
    content: str = ""
    finish_reason: str | None = None
    usage: TokenUsage | None = None


class ProviderError(Exception):
    def __init__(
        self,
        *,
        code: str,
        detail: str,
        retryable: bool,
        status_code: int = 502,
    ) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.retryable = retryable
        self.status_code = status_code


class LLMProvider(Protocol):
    name: str

    async def complete(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> CompletionResponse: ...

    def stream(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> AsyncIterator[StreamEvent]: ...
