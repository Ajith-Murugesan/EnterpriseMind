from app.core.config import Settings, get_settings
from app.llm.fake import FakeLLMProvider
from app.llm.groq import GroqProvider
from app.llm.types import EffectiveModelSettings, LLMProvider, ProviderError


def create_provider(settings: Settings | None = None) -> LLMProvider:
    settings = settings or get_settings()
    if settings.llm_provider == "fake":
        return FakeLLMProvider()
    if settings.llm_provider == "groq" and settings.groq_api_key is not None:
        return GroqProvider(
            api_key=settings.groq_api_key.get_secret_value(),
            base_url=settings.groq_base_url,
        )
    raise ProviderError(
        code="provider_configuration_invalid",
        detail="The configured language model provider is unavailable.",
        retryable=False,
        status_code=503,
    )


def resolve_model_settings(
    *,
    requested_model: str | None = None,
    requested_temperature: float | None = None,
    requested_max_tokens: int | None = None,
    settings: Settings | None = None,
) -> EffectiveModelSettings:
    settings = settings or get_settings()
    model = requested_model or settings.llm_default_model
    if model not in settings.llm_allowed_models:
        raise ProviderError(
            code="model_not_allowed",
            detail="The requested language model is not in the configured allowlist.",
            retryable=False,
            status_code=400,
        )
    return EffectiveModelSettings(
        provider=settings.llm_provider,
        model=model,
        temperature=(
            requested_temperature if requested_temperature is not None else settings.llm_temperature
        ),
        max_tokens=requested_max_tokens or settings.llm_max_tokens,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
