from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from groq import APITimeoutError, AuthenticationError, RateLimitError
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from pydantic import ValidationError

from app.llm.groq import GroqProvider, _langchain_messages
from app.llm.types import (
    ChatMessage,
    CompletionRequest,
    EffectiveModelSettings,
    MessageRole,
    ProviderError,
    StreamEventType,
)


def _settings() -> EffectiveModelSettings:
    return EffectiveModelSettings(
        provider="groq",
        model="llama-test",
        temperature=0.1,
        max_tokens=256,
        timeout_seconds=5,
        max_retries=2,
    )


def _request(*, response_format: dict[str, Any] | None = None) -> CompletionRequest:
    return CompletionRequest(
        messages=[
            ChatMessage(role=MessageRole.SYSTEM, content="Follow policy."),
            ChatMessage(role=MessageRole.USER, content="Summarize."),
            ChatMessage(role=MessageRole.ASSISTANT, content="Working."),
            ChatMessage(
                role=MessageRole.TOOL,
                content='{"status":"approved"}',
                tool_call_id="call-1",
            ),
        ],
        response_format=response_format,
    )


class StubChatModel:
    def __init__(
        self,
        *,
        response: AIMessage | Exception | None = None,
        chunks: list[AIMessageChunk] | None = None,
    ) -> None:
        self.response = response
        self.chunks = chunks or []
        self.bound: dict[str, Any] = {}
        self.messages: list[Any] = []

    def bind(self, **kwargs: Any) -> "StubChatModel":
        self.bound = kwargs
        return self

    async def ainvoke(self, messages: list[Any]) -> AIMessage:
        self.messages = messages
        if isinstance(self.response, Exception):
            raise self.response
        assert self.response is not None
        return self.response

    async def astream(self, messages: list[Any]) -> AsyncIterator[AIMessageChunk]:
        self.messages = messages
        for chunk in self.chunks:
            yield chunk


def test_converts_application_messages_to_langchain_messages() -> None:
    messages = _langchain_messages(_request())

    assert isinstance(messages[0], SystemMessage)
    assert isinstance(messages[1], HumanMessage)
    assert isinstance(messages[2], AIMessage)
    assert isinstance(messages[3], ToolMessage)
    assert messages[3].tool_call_id == "call-1"


def test_tool_message_requires_real_call_id() -> None:
    with pytest.raises(ValidationError, match="tool_call_id is required"):
        ChatMessage(role=MessageRole.TOOL, content="result")


def test_provider_normalizes_groq_openai_path() -> None:
    provider = GroqProvider(
        api_key="test-key",
        base_url="https://api.groq.com/openai/v1/",
    )

    assert provider._base_url == "https://api.groq.com"


async def test_completion_maps_langchain_response_and_structured_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = StubChatModel(
        response=AIMessage(
            content=[{"type": "text", "text": "Approved answer"}],
            response_metadata={
                "model_name": "llama-returned",
                "finish_reason": "stop",
                "x_groq": {"id": "request-123"},
            },
            usage_metadata={
                "input_tokens": 10,
                "output_tokens": 4,
                "total_tokens": 14,
            },
        )
    )
    provider = GroqProvider(api_key="test-key", base_url="https://groq.test/v1/")
    monkeypatch.setattr(provider, "_model", lambda *_args, **_kwargs: model)

    response = await provider.complete(
        _request(response_format={"type": "json_object"}),
        _settings(),
    )

    assert model.bound == {"response_format": {"type": "json_object"}}
    assert response.content == "Approved answer"
    assert response.model == "llama-returned"
    assert response.finish_reason == "stop"
    assert response.provider_request_id == "request-123"
    assert response.usage.model_dump() == {
        "prompt_tokens": 10,
        "completion_tokens": 4,
        "total_tokens": 14,
    }


async def test_stream_maps_tokens_usage_and_structured_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = StubChatModel(
        chunks=[
            AIMessageChunk(content="Approved "),
            AIMessageChunk(
                content="answer",
                response_metadata={"finish_reason": "stop"},
                usage_metadata={
                    "input_tokens": 8,
                    "output_tokens": 2,
                    "total_tokens": 10,
                },
            ),
        ]
    )
    provider = GroqProvider(api_key="test-key", base_url="https://groq.test/v1")
    monkeypatch.setattr(provider, "_model", lambda *_args, **_kwargs: model)

    events = [
        event
        async for event in provider.stream(
            _request(response_format={"type": "json_object"}),
            _settings(),
        )
    ]

    assert model.bound == {"response_format": {"type": "json_object"}}
    assert [event.type for event in events] == [
        StreamEventType.TOKEN,
        StreamEventType.TOKEN,
        StreamEventType.COMPLETED,
    ]
    assert "".join(event.content for event in events) == "Approved answer"
    assert events[-1].finish_reason == "stop"
    assert events[-1].usage is not None
    assert events[-1].usage.total_tokens == 10


@pytest.mark.parametrize(
    ("error", "code", "retryable"),
    [
        (
            AuthenticationError(
                "invalid key",
                response=httpx.Response(
                    401,
                    request=httpx.Request("POST", "https://groq.test"),
                ),
                body=None,
            ),
            "provider_authentication_failed",
            False,
        ),
        (
            RateLimitError(
                "limited",
                response=httpx.Response(
                    429,
                    request=httpx.Request("POST", "https://groq.test"),
                ),
                body=None,
            ),
            "provider_rate_limited",
            True,
        ),
        (
            APITimeoutError(httpx.Request("POST", "https://groq.test")),
            "provider_unavailable",
            True,
        ),
    ],
)
async def test_completion_maps_groq_errors(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    code: str,
    retryable: bool,
) -> None:
    model = StubChatModel(response=error)
    provider = GroqProvider(api_key="test-key", base_url="https://groq.test/v1")
    monkeypatch.setattr(provider, "_model", lambda *_args, **_kwargs: model)

    with pytest.raises(ProviderError) as raised:
        await provider.complete(_request(), _settings())

    assert raised.value.code == code
    assert raised.value.retryable is retryable
