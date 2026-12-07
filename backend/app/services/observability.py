import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.db.models import AgentExecution, ModelTrace, ToolExecution
from app.db.session import engine
from app.llm.fake import FakeLLMProvider
from app.llm.types import ChatMessage, CompletionRequest, EffectiveModelSettings, MessageRole
from app.schemas.observability import (
    DependencyStatus,
    EvaluationCaseResult,
    EvaluationMetric,
    EvaluationReport,
    ModelTraceItem,
    ObservabilityOverview,
    OperationalAlert,
    OperationalMetric,
    ToolTraceItem,
    TraceDetail,
    TraceSummary,
    WorkflowTraceItem,
)
from app.services.agents import classify_workflow

logger = logging.getLogger(__name__)
EVALUATION_DATASET = Path(__file__).parents[2] / "evaluation" / "ai_v1.json"


async def dependency_status() -> dict[str, DependencyStatus]:
    dependencies: dict[str, DependencyStatus] = {}
    try:
        async with asyncio.timeout(2), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        dependencies["database"] = DependencyStatus(status="ok")
    except (TimeoutError, SQLAlchemyError):
        logger.exception("database_readiness_failed")
        dependencies["database"] = DependencyStatus(
            status="degraded",
            detail="Database connectivity check failed.",
        )

    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        async with asyncio.timeout(2):
            await redis.ping()
        dependencies["redis"] = DependencyStatus(status="ok")
    except (TimeoutError, RedisError, OSError):
        logger.exception("redis_readiness_failed")
        dependencies["redis"] = DependencyStatus(
            status="degraded",
            detail="Redis is unavailable; durable PostgreSQL fallback remains active.",
        )
    finally:
        await redis.aclose()

    provider_ready = settings.llm_provider != "groq" or (
        settings.groq_api_key is not None
        and bool(settings.groq_api_key.get_secret_value())
    )
    dependencies["model_provider"] = DependencyStatus(
        status="ok" if provider_ready else "degraded",
        detail=None if provider_ready else "Groq credentials are not configured.",
    )
    return dependencies


async def observability_overview(session: AsyncSession) -> ObservabilityOverview:
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(hours=24)
    model_total, model_failed = await _status_counts(
        session,
        ModelTrace,
        ModelTrace.created_at,
        ModelTrace.status,
        since,
        {"failed"},
    )
    workflow_total, workflow_failed = await _status_counts(
        session,
        AgentExecution,
        AgentExecution.created_at,
        AgentExecution.status,
        since,
        {"failed", "timed_out"},
    )
    durations = list(
        await session.scalars(
            select(ModelTrace.duration_ms).where(
                ModelTrace.created_at >= since,
                ModelTrace.duration_ms.is_not(None),
            )
        )
    )
    provider_error_rate = model_failed / model_total if model_total else 0
    workflow_failure_rate = workflow_failed / workflow_total if workflow_total else 0
    p95_latency = _percentile(durations, 0.95)
    metrics = [
        _metric(
            "Provider error rate",
            provider_error_rate,
            "ratio",
            settings.alert_provider_error_rate,
        ),
        _metric(
            "Workflow failure rate",
            workflow_failure_rate,
            "ratio",
            settings.alert_workflow_failure_rate,
        ),
        _metric(
            "Model p95 latency",
            p95_latency,
            "ms",
            settings.alert_p95_latency_ms,
        ),
    ]
    dependencies = await dependency_status()
    alerts = _alerts(metrics, dependencies)
    return ObservabilityOverview(
        generated_at=datetime.now(UTC),
        status="degraded" if alerts else "ok",
        dependencies=dependencies,
        metrics=metrics,
        alerts=alerts,
        trace_export_enabled=bool(settings.langfuse_otel_endpoint),
    )


async def list_traces(session: AsyncSession, *, limit: int = 50) -> list[TraceSummary]:
    model_rows = list(
        await session.scalars(
            select(ModelTrace)
            .where(ModelTrace.trace_id.is_not(None))
            .order_by(ModelTrace.created_at.desc())
            .limit(limit * 4)
        )
    )
    tool_rows = list(
        await session.scalars(
            select(ToolExecution)
            .where(ToolExecution.trace_id.is_not(None))
            .order_by(ToolExecution.started_at.desc())
            .limit(limit * 4)
        )
    )
    workflow_rows = list(
        await session.scalars(
            select(AgentExecution)
            .where(AgentExecution.trace_id.is_not(None))
            .order_by(AgentExecution.created_at.desc())
            .limit(limit * 2)
        )
    )
    grouped: dict[str, dict[str, object]] = {}
    for row, started, completed, status, duration in [
        *[
            (item, item.created_at, item.completed_at, item.status, item.duration_ms)
            for item in model_rows
        ],
        *[
            (item, item.started_at, item.completed_at, item.status, item.duration_ms)
            for item in tool_rows
        ],
        *[
            (
                item,
                item.created_at,
                item.completed_at,
                item.status,
                (
                    (item.completed_at - item.started_at).total_seconds() * 1000
                    if item.completed_at and item.started_at
                    else None
                ),
            )
            for item in workflow_rows
        ],
    ]:
        trace_id = row.trace_id
        if trace_id is None:
            continue
        summary = grouped.setdefault(
            trace_id,
            {
                "started_at": started,
                "completed_at": completed,
                "statuses": [],
                "durations": [],
                "model_calls": 0,
                "tool_calls": 0,
                "workflow_runs": 0,
            },
        )
        summary["started_at"] = min(summary["started_at"], started)
        if completed is not None:
            current_completed = summary["completed_at"]
            summary["completed_at"] = (
                max(current_completed, completed) if current_completed else completed
            )
        summary["statuses"].append(status)
        if duration is not None:
            summary["durations"].append(duration)
        if isinstance(row, ModelTrace):
            summary["model_calls"] += 1
        elif isinstance(row, ToolExecution):
            summary["tool_calls"] += 1
        else:
            summary["workflow_runs"] += 1
    results = [
        TraceSummary(
            trace_id=trace_id,
            started_at=values["started_at"],
            completed_at=values["completed_at"],
            status=(
                "failed"
                if any(
                    status in {"failed", "timed_out", "blocked"}
                    for status in values["statuses"]
                )
                else "completed"
            ),
            model_calls=values["model_calls"],
            tool_calls=values["tool_calls"],
            workflow_runs=values["workflow_runs"],
            errors=sum(
                status in {"failed", "timed_out", "blocked"} for status in values["statuses"]
            ),
            duration_ms=max(values["durations"], default=None),
        )
        for trace_id, values in grouped.items()
    ]
    return sorted(results, key=lambda item: item.started_at, reverse=True)[:limit]


async def trace_detail(session: AsyncSession, trace_id: str) -> TraceDetail | None:
    models = list(
        await session.scalars(
            select(ModelTrace)
            .where(ModelTrace.trace_id == trace_id)
            .order_by(ModelTrace.created_at)
        )
    )
    tools = list(
        await session.scalars(
            select(ToolExecution)
            .where(ToolExecution.trace_id == trace_id)
            .order_by(ToolExecution.started_at)
        )
    )
    workflows = list(
        await session.scalars(
            select(AgentExecution)
            .where(AgentExecution.trace_id == trace_id)
            .options(selectinload(AgentExecution.checkpoints))
            .order_by(AgentExecution.created_at)
        )
    )
    if not models and not tools and not workflows:
        return None
    return TraceDetail(
        trace_id=trace_id,
        models=[ModelTraceItem.model_validate(item, from_attributes=True) for item in models],
        tools=[ToolTraceItem.model_validate(item, from_attributes=True) for item in tools],
        workflows=[
            WorkflowTraceItem(
                id=item.id,
                display_id=item.display_id,
                workflow_type=item.workflow_type,
                intent=item.intent,
                route=item.route,
                status=item.status,
                current_node=item.current_node,
                error_code=item.error_code,
                created_at=item.created_at,
                completed_at=item.completed_at,
                checkpoint_nodes=[checkpoint.node for checkpoint in item.checkpoints],
            )
            for item in workflows
        ],
    )


async def run_deterministic_evaluation() -> EvaluationReport:
    dataset = json.loads(EVALUATION_DATASET.read_text())
    case_results: list[EvaluationCaseResult] = []
    agent_passed = 0
    for case in dataset["agent_cases"]:
        plan = classify_workflow(case["input"], workflow_type=case.get("workflow_type", "auto"))
        passed = plan.intent == case["expected_intent"] and plan.route == case["expected_route"]
        agent_passed += int(passed)
        case_results.append(
            EvaluationCaseResult(
                case_id=case["id"],
                suite="agent",
                passed=passed,
                detail=f"intent={plan.intent}; route={','.join(plan.route)}",
            )
        )
    provider = FakeLLMProvider()
    settings = EffectiveModelSettings(
        provider="fake",
        model="fake-enterprise-model",
        temperature=0,
        max_tokens=256,
        timeout_seconds=5,
        max_retries=0,
    )
    llm_passed = 0
    latencies: list[float] = []
    for case in dataset["llm_cases"]:
        started = perf_counter()
        response = await provider.complete(
            CompletionRequest(
                messages=[ChatMessage(role=MessageRole.USER, content=case["input"])]
            ),
            settings,
        )
        latencies.append((perf_counter() - started) * 1000)
        passed = bool(response.content) and response.usage.total_tokens > 0
        llm_passed += int(passed)
        case_results.append(
            EvaluationCaseResult(
                case_id=case["id"],
                suite="llm",
                passed=passed,
                detail=f"schema_valid={passed}; total_tokens={response.usage.total_tokens}",
            )
        )
    agent_accuracy = agent_passed / len(dataset["agent_cases"])
    llm_validity = llm_passed / len(dataset["llm_cases"])
    p95_latency = _percentile(latencies, 0.95)
    metrics = [
        _evaluation_metric("agent_accuracy", agent_accuracy, dataset["baseline"]["agent_accuracy"]),
        _evaluation_metric(
            "llm_schema_validity",
            llm_validity,
            dataset["baseline"]["llm_schema_validity"],
        ),
        _evaluation_metric(
            "llm_p95_latency_ms",
            p95_latency,
            dataset["baseline"]["llm_p95_latency_ms"],
            lower_is_better=True,
        ),
    ]
    return EvaluationReport(
        dataset_version=dataset["version"],
        generated_at=datetime.now(UTC),
        passed=all(metric.passed for metric in metrics) and all(
            result.passed for result in case_results
        ),
        metrics=metrics,
        cases=case_results,
    )


async def _status_counts(
    session: AsyncSession,
    model,
    created_column,
    status_column,
    since: datetime,
    failure_statuses: set[str],
) -> tuple[int, int]:
    total = await session.scalar(
        select(func.count()).select_from(model).where(created_column >= since)
    ) or 0
    failed = await session.scalar(
        select(func.count())
        .select_from(model)
        .where(created_column >= since, status_column.in_(failure_statuses))
    ) or 0
    return total, failed


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * percentile)))
    return float(ordered[index])


def _metric(name: str, value: float, unit: str, threshold: float) -> OperationalMetric:
    ratio = value / threshold if threshold else 0
    status = "critical" if ratio >= 1.5 else "warning" if ratio >= 1 else "healthy"
    return OperationalMetric(name=name, value=value, unit=unit, status=status)


def _alerts(
    metrics: list[OperationalMetric],
    dependencies: dict[str, DependencyStatus],
) -> list[OperationalAlert]:
    alerts = [
        OperationalAlert(
            code=f"{metric.name.casefold().replace(' ', '_')}_high",
            severity=metric.status,
            title=f"{metric.name} threshold exceeded",
            detail=f"Current value: {metric.value:.3f} {metric.unit}.",
            runbook="/docs/runbooks/observability.md",
        )
        for metric in metrics
        if metric.status != "healthy"
    ]
    alerts.extend(
        OperationalAlert(
            code=f"{name}_unavailable",
            severity="critical" if name == "database" else "warning",
            title=f"{name.replace('_', ' ').title()} dependency degraded",
            detail=status.detail or "Dependency health check failed.",
            runbook="/docs/runbooks/observability.md",
        )
        for name, status in dependencies.items()
        if status.status == "degraded"
    )
    return alerts


def _evaluation_metric(
    name: str,
    value: float,
    threshold: float,
    *,
    lower_is_better: bool = False,
) -> EvaluationMetric:
    passed = value <= threshold if lower_is_better else value >= threshold
    return EvaluationMetric(name=name, value=value, threshold=threshold, passed=passed)
