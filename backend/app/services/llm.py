from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.context import current_request_id, current_trace_id
from app.core.errors import AppError
from app.core.metrics import MODEL_CALLS
from app.db.models import ModelConfiguration, ModelTrace
from app.llm.factory import create_provider, resolve_model_settings
from app.llm.types import (
    CompletionRequest,
    CompletionResponse,
    EffectiveModelSettings,
    LLMProvider,
    ProviderError,
)
from app.schemas.llm import ModelConfigurationUpdate


def finish_model_trace(
    trace: ModelTrace,
    *,
    status: str,
    error_code: str | None = None,
) -> None:
    completed_at = datetime.now(UTC)
    trace.status = status
    trace.error_code = error_code
    trace.completed_at = completed_at
    trace.duration_ms = max(
        0,
        (completed_at - trace.created_at).total_seconds() * 1000,
    )
    MODEL_CALLS.labels(
        provider=trace.provider,
        model=trace.model,
        status=status,
    ).inc()


async def get_active_model_configuration(session: AsyncSession) -> ModelConfiguration:
    configuration = await session.scalar(
        select(ModelConfiguration).where(ModelConfiguration.is_active.is_(True))
    )
    if configuration is None:
        raise AppError(
            status_code=503,
            code="model_configuration_missing",
            title="Model configuration is unavailable",
            detail="No active language model configuration exists.",
        )
    return configuration


async def replace_model_configuration(
    session: AsyncSession,
    *,
    payload: ModelConfigurationUpdate,
    created_by_id: str,
) -> ModelConfiguration:
    settings = get_settings()
    if payload.provider == "groq" and (
        settings.groq_api_key is None or not settings.groq_api_key.get_secret_value()
    ):
        raise AppError(
            status_code=422,
            code="provider_configuration_invalid",
            title="Provider configuration is invalid",
            detail="Configure the backend Groq API key before activating the Groq provider.",
        )
    await session.execute(
        update(ModelConfiguration)
        .where(ModelConfiguration.is_active.is_(True))
        .values(is_active=False)
    )
    configuration = ModelConfiguration(
        **payload.model_dump(),
        is_active=True,
        created_by_id=created_by_id,
    )
    session.add(configuration)
    await session.commit()
    await session.refresh(configuration)
    return configuration


async def resolve_active_execution(
    session: AsyncSession,
    request: CompletionRequest,
) -> tuple[LLMProvider, EffectiveModelSettings]:
    configuration = await get_active_model_configuration(session)
    app_settings = get_settings().model_copy(
        update={
            "llm_provider": configuration.provider,
            "llm_allowed_models": configuration.allowed_models,
            "llm_default_model": configuration.default_model,
            "llm_temperature": configuration.temperature,
            "llm_max_tokens": configuration.max_tokens,
            "llm_timeout_seconds": configuration.timeout_seconds,
            "llm_max_retries": configuration.max_retries,
        }
    )
    effective = resolve_model_settings(
        requested_model=request.model,
        requested_temperature=request.temperature,
        requested_max_tokens=request.max_tokens,
        settings=app_settings,
    )
    return create_provider(app_settings), effective


async def execute_completion(
    session: AsyncSession,
    *,
    request: CompletionRequest,
    user_id: str,
    prompt_name: str | None = None,
    prompt_version: int | None = None,
) -> tuple[ModelTrace, CompletionResponse]:
    provider, effective = await resolve_active_execution(session, request)
    trace = ModelTrace(
        user_id=user_id,
        trace_id=current_trace_id(),
        request_id=current_request_id(),
        workflow_id=None,
        provider=effective.provider,
        model=effective.model,
        prompt_name=prompt_name,
        prompt_version=prompt_version,
        status="running",
        effective_settings=effective.model_dump(),
        usage=None,
        error_code=None,
        created_at=datetime.now(UTC),
        completed_at=None,
        duration_ms=None,
    )
    session.add(trace)
    await session.flush()
    try:
        response = await provider.complete(request, effective)
    except ProviderError as error:
        finish_model_trace(trace, status="failed", error_code=error.code)
        await session.commit()
        raise
    finish_model_trace(trace, status="completed")
    trace.usage = response.usage.model_dump()
    await session.commit()
    await session.refresh(trace)
    return trace, response
