import pytest
from pydantic import BaseModel

from app.core.config import Settings
from app.llm.factory import create_provider, resolve_model_settings
from app.llm.fake import FakeLLMProvider
from app.llm.structured import complete_structured
from app.llm.types import (
    ChatMessage,
    CompletionRequest,
    MessageRole,
    ProviderError,
    StreamEventType,
)


def _settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="fake",
        llm_allowed_models=["model-a", "model-b"],
        llm_default_model="model-a",
        **overrides,
    )


def test_model_resolution_enforces_allowlist_and_overrides() -> None:
    settings = resolve_model_settings(
        requested_model="model-b",
        requested_temperature=0.4,
        requested_max_tokens=100,
        settings=_settings(),
    )

    assert settings.model == "model-b"
    assert settings.temperature == 0.4
    assert settings.max_tokens == 100

    with pytest.raises(ProviderError, match="allowlist") as error:
        resolve_model_settings(requested_model="unapproved", settings=_settings())
    assert error.value.code == "model_not_allowed"


def test_provider_factory_uses_deterministic_fake() -> None:
    provider = create_provider(_settings())
    assert isinstance(provider, FakeLLMProvider)


async def test_fake_provider_streams_typed_events() -> None:
    provider = FakeLLMProvider(["hello enterprise"])
    request = CompletionRequest(messages=[ChatMessage(role=MessageRole.USER, content="hello")])
    settings = resolve_model_settings(settings=_settings())

    events = [event async for event in provider.stream(request, settings)]

    assert [event.type for event in events] == [
        StreamEventType.TOKEN,
        StreamEventType.TOKEN,
        StreamEventType.COMPLETED,
    ]
    assert events[-1].usage is not None


class StructuredAnswer(BaseModel):
    answer: str
    confidence: float


async def test_structured_output_repairs_once_then_validates() -> None:
    provider = FakeLLMProvider(
        [
            "not json",
            '{"answer": "Grounded result", "confidence": 0.9}',
        ]
    )
    request = CompletionRequest(messages=[ChatMessage(role=MessageRole.USER, content="answer")])

    result = await complete_structured(
        provider=provider,
        request=request,
        settings=resolve_model_settings(settings=_settings()),
        response_model=StructuredAnswer,
        repair_attempts=1,
    )

    assert result == StructuredAnswer(answer="Grounded result", confidence=0.9)
    assert len(provider.requests) == 2


async def test_structured_output_never_returns_invalid_success() -> None:
    provider = FakeLLMProvider(["{}", "{}"])
    request = CompletionRequest(messages=[ChatMessage(role=MessageRole.USER, content="answer")])

    with pytest.raises(ProviderError) as error:
        await complete_structured(
            provider=provider,
            request=request,
            settings=resolve_model_settings(settings=_settings()),
            response_model=StructuredAnswer,
            repair_attempts=1,
        )

    assert error.value.code == "structured_output_invalid"
