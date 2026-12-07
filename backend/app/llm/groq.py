from collections.abc import AsyncIterator
from typing import Any

from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_groq import ChatGroq

from app.llm.types import (
    CompletionRequest,
    CompletionResponse,
    EffectiveModelSettings,
    MessageRole,
    ProviderError,
    StreamEvent,
    StreamEventType,
    TokenUsage,
)


def _langchain_messages(request: CompletionRequest) -> list[BaseMessage]:
    messages: list[BaseMessage] = []
    for message in request.messages:
        if message.role == MessageRole.SYSTEM:
            messages.append(SystemMessage(content=message.content))
        elif message.role == MessageRole.ASSISTANT:
            messages.append(AIMessage(content=message.content))
        elif message.role == MessageRole.TOOL:
            messages.append(
                ToolMessage(
                    content=message.content,
                    tool_call_id=message.tool_call_id,
                )
            )
        else:
            messages.append(HumanMessage(content=message.content))
    return messages


def _text_content(content: str | list[str | dict[str, Any]]) -> str:
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block.get("text"), str):
            parts.append(block["text"])
    return "".join(parts)


def _token_usage(message: AIMessage) -> TokenUsage:
    usage = message.usage_metadata or {}
    return TokenUsage(
        prompt_tokens=int(usage.get("input_tokens", 0)),
        completion_tokens=int(usage.get("output_tokens", 0)),
        total_tokens=int(usage.get("total_tokens", 0)),
    )


def _provider_request_id(message: AIMessage) -> str | None:
    groq_metadata = message.response_metadata.get("x_groq")
    if isinstance(groq_metadata, dict) and isinstance(groq_metadata.get("id"), str):
        return groq_metadata["id"]
    return None


def _provider_error(error: Exception) -> ProviderError:
    if isinstance(error, AuthenticationError):
        return ProviderError(
            code="provider_authentication_failed",
            detail="The language model provider rejected its backend credentials.",
            retryable=False,
            status_code=502,
        )
    if isinstance(error, RateLimitError):
        return ProviderError(
            code="provider_rate_limited",
            detail="The language model provider rate limit was reached.",
            retryable=True,
            status_code=503,
        )
    if isinstance(error, (APITimeoutError, APIConnectionError)):
        return ProviderError(
            code="provider_unavailable",
            detail="The language model provider could not be reached.",
            retryable=True,
            status_code=503,
        )
    if isinstance(error, APIStatusError):
        retryable = error.status_code in {408, 409, 429} or error.status_code >= 500
        return ProviderError(
            code="provider_unavailable" if retryable else "provider_request_rejected",
            detail=(
                "The language model provider is temporarily unavailable."
                if retryable
                else "The language model provider rejected the request."
            ),
            retryable=retryable,
            status_code=503 if retryable else 502,
        )
    raise TypeError("Unsupported Groq provider error.") from error


class GroqProvider:
    name = "groq"

    def __init__(self, *, api_key: str, base_url: str) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/").removesuffix("/openai/v1")

    def _model(
        self,
        settings: EffectiveModelSettings,
        *,
        streaming: bool,
    ) -> ChatGroq:
        return ChatGroq(
            api_key=self._api_key,
            base_url=self._base_url,
            model=settings.model,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
            timeout=settings.timeout_seconds,
            max_retries=settings.max_retries,
            streaming=streaming,
        )

    async def complete(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> CompletionResponse:
        model = self._model(settings, streaming=False)
        runnable = (
            model.bind(response_format=request.response_format)
            if request.response_format is not None
            else model
        )
        try:
            message = await runnable.ainvoke(_langchain_messages(request))
        except (
            AuthenticationError,
            RateLimitError,
            APITimeoutError,
            APIConnectionError,
            APIStatusError,
        ) as error:
            raise _provider_error(error) from error
        if not isinstance(message, AIMessage):
            raise ProviderError(
                code="provider_invalid_response",
                detail="The language model provider returned an invalid response.",
                retryable=False,
            )
        finish_reason = message.response_metadata.get("finish_reason")
        return CompletionResponse(
            content=_text_content(message.content),
            model=str(message.response_metadata.get("model_name") or settings.model),
            finish_reason=finish_reason if isinstance(finish_reason, str) else None,
            usage=_token_usage(message),
            provider_request_id=_provider_request_id(message),
        )

    async def stream(
        self,
        request: CompletionRequest,
        settings: EffectiveModelSettings,
    ) -> AsyncIterator[StreamEvent]:
        model = self._model(settings, streaming=True)
        runnable = (
            model.bind(response_format=request.response_format)
            if request.response_format is not None
            else model
        )
        finish_reason: str | None = None
        usage: TokenUsage | None = None
        try:
            async for chunk in runnable.astream(_langchain_messages(request)):
                content = _text_content(chunk.content)
                if content:
                    yield StreamEvent(type=StreamEventType.TOKEN, content=content)
                chunk_finish_reason = chunk.response_metadata.get("finish_reason")
                if isinstance(chunk_finish_reason, str):
                    finish_reason = chunk_finish_reason
                if chunk.usage_metadata is not None:
                    usage = TokenUsage(
                        prompt_tokens=int(chunk.usage_metadata.get("input_tokens", 0)),
                        completion_tokens=int(chunk.usage_metadata.get("output_tokens", 0)),
                        total_tokens=int(chunk.usage_metadata.get("total_tokens", 0)),
                    )
        except (
            AuthenticationError,
            RateLimitError,
            APITimeoutError,
            APIConnectionError,
            APIStatusError,
        ) as error:
            raise _provider_error(error) from error
        yield StreamEvent(
            type=StreamEventType.COMPLETED,
            finish_reason=finish_reason,
            usage=usage,
        )
