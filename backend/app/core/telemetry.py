import base64
import logging

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_configured = False


def configure_telemetry(application: FastAPI, engine: AsyncEngine) -> None:
    global _configured
    if _configured:
        return
    settings = get_settings()
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": settings.observability_service_name,
                "deployment.environment": settings.environment,
                "service.version": settings.app_version,
            }
        ),
        sampler=ParentBased(TraceIdRatioBased(settings.observability_sample_rate)),
    )
    if settings.langfuse_otel_endpoint:
        headers: dict[str, str] = {}
        if settings.langfuse_public_key and settings.langfuse_secret_key:
            credentials = (
                f"{settings.langfuse_public_key}:"
                f"{settings.langfuse_secret_key.get_secret_value()}"
            )
            encoded = base64.b64encode(credentials.encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"
        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(
                    endpoint=settings.langfuse_otel_endpoint,
                    headers=headers,
                )
            )
        )
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(
        application,
        tracer_provider=provider,
        excluded_urls="/api/v1/health/live,/metrics",
    )
    HTTPXClientInstrumentor().instrument(tracer_provider=provider)
    SQLAlchemyInstrumentor().instrument(
        engine=engine.sync_engine,
        tracer_provider=provider,
    )
    _configured = True
    logger.info(
        "telemetry_configured",
        extra={"trace_export_enabled": bool(settings.langfuse_otel_endpoint)},
    )
