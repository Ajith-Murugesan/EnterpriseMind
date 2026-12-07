from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import PermissionCode
from app.db.models import (
    AgentExecution,
    ApprovalRequest,
    Conversation,
    Document,
    Message,
    MessageCitation,
    ModelTrace,
    Report,
    User,
)
from app.schemas.analytics import (
    ActivityItem,
    AgentAnalyticsResponse,
    AgentFailureRow,
    AnalyticsBucket,
    LlmUsageResponse,
    MetricValue,
    ModelUsageRow,
    OverviewResponse,
    RagAnalyticsResponse,
    RagOutcomeRow,
    StatusCount,
)
from app.services.document_access import accessible_documents


def analytics_range(days: int) -> tuple[datetime, datetime]:
    end = datetime.now(UTC)
    return end - timedelta(days=days), end


async def get_overview(
    session: AsyncSession,
    *,
    user: User,
) -> OverviewResponse:
    start, end = analytics_range(30)
    conversations = (
        await session.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(
                Conversation.user_id == user.id,
                Conversation.status != "deleted",
            )
        )
        or 0
    )
    documents = (
        await session.scalar(
            select(func.count())
            .select_from(Document)
            .where(accessible_documents(user))
        )
        or 0
    )
    questions = (
        await session.scalar(
            select(func.count())
            .select_from(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.user_id == user.id,
                Message.role == "user",
                Message.status == "completed",
                Message.created_at >= start,
            )
        )
        or 0
    )
    agents = (
        await session.scalar(
            select(func.count())
            .select_from(AgentExecution)
            .where(
                AgentExecution.requester_user_id == user.id,
                AgentExecution.created_at >= start,
            )
        )
        or 0
    )
    reports = (
        await session.scalar(
            select(func.count())
            .select_from(Report)
            .where(Report.owner_user_id == user.id, Report.created_at >= start)
        )
        or 0
    )
    approval_permissions = {
        PermissionCode.APPROVAL_REVIEW,
        PermissionCode.ADMIN_MANAGE,
    } & _permissions(user)
    approvals = (
        await session.scalar(
            select(func.count())
            .select_from(ApprovalRequest)
            .where(ApprovalRequest.status == "pending")
        )
        or 0
        if approval_permissions
        else 0
    )
    activities = await _recent_activity(session, user=user)
    return OverviewResponse(
        range_start=start,
        range_end=end,
        inclusion=(
            "Counts include the current user's accessible records; questions, workflows, and "
            "reports use the trailing 30-day UTC window."
        ),
        counts={
            "conversations": conversations,
            "documents": documents,
            "questions": questions,
            "agent_executions": agents,
            "pending_approvals": approvals,
            "reports": reports,
        },
        recent_activity=activities,
    )


async def get_llm_usage(
    session: AsyncSession,
    *,
    user: User,
    days: int,
    model: str | None,
    status: str | None,
    scope: str,
) -> LlmUsageResponse:
    start, end = analytics_range(days)
    filters = [ModelTrace.created_at >= start, ModelTrace.created_at <= end]
    if scope == "mine" or not _can_monitor_all(user):
        filters.append(ModelTrace.user_id == user.id)
    if model:
        filters.append(ModelTrace.model == model)
    if status:
        filters.append(ModelTrace.status == status)
    traces = list((await session.scalars(select(ModelTrace).where(*filters))).all())
    grouped: dict[str, list[ModelTrace]] = defaultdict(list)
    daily = Counter[str]()
    for trace in traces:
        grouped[trace.model].append(trace)
        daily[trace.created_at.date().isoformat()] += 1
    model_rows: list[ModelUsageRow] = []
    all_latencies: list[float] = []
    total_input = 0
    total_output = 0
    usage_available = False
    for model_name, items in sorted(grouped.items()):
        latencies = [item.duration_ms for item in items if item.duration_ms is not None]
        all_latencies.extend(latencies)
        item_input = [
            int(item.usage.get("prompt_tokens", 0))
            for item in items
            if isinstance(item.usage, dict)
        ]
        item_output = [
            int(item.usage.get("completion_tokens", 0))
            for item in items
            if isinstance(item.usage, dict)
        ]
        available = bool(item_input or item_output)
        usage_available = usage_available or available
        total_input += sum(item_input)
        total_output += sum(item_output)
        model_rows.append(
            ModelUsageRow(
                model=model_name,
                requests=len(items),
                completed=sum(item.status == "completed" for item in items),
                failed=sum(item.status == "failed" for item in items),
                rate_limited=sum(item.error_code == "rate_limit_exceeded" for item in items),
                median_latency_ms=median(latencies) if latencies else None,
                input_tokens=sum(item_input) if available else None,
                output_tokens=sum(item_output) if available else None,
                token_usage_available=available,
            )
        )
    return LlmUsageResponse(
        range_start=start,
        range_end=end,
        totals={
            "requests": MetricValue(value=len(traces), unit="requests"),
            "median_latency": MetricValue(
                value=median(all_latencies) if all_latencies else None,
                unit="milliseconds",
                unavailable=not all_latencies,
            ),
            "input_tokens": MetricValue(
                value=total_input if usage_available else None,
                unit="tokens",
                unavailable=not usage_available,
            ),
            "output_tokens": MetricValue(
                value=total_output if usage_available else None,
                unit="tokens",
                unavailable=not usage_available,
            ),
        },
        daily=[AnalyticsBucket(date=date, count=count) for date, count in sorted(daily.items())],
        models=model_rows,
    )


async def get_agent_analytics(
    session: AsyncSession,
    *,
    user: User,
    days: int,
    status: str | None,
) -> AgentAnalyticsResponse:
    start, end = analytics_range(days)
    filters = [AgentExecution.created_at >= start, AgentExecution.created_at <= end]
    if not _can_monitor_all(user):
        filters.append(AgentExecution.requester_user_id == user.id)
    if status:
        filters.append(AgentExecution.status == status)
    executions = list((await session.scalars(select(AgentExecution).where(*filters))).all())
    durations = [
        (item.completed_at - item.started_at).total_seconds() * 1000
        for item in executions
        if item.completed_at is not None and item.started_at is not None
    ]
    tool_calls = [
        int(item.state.get("tool_calls", 0))
        for item in executions
        if isinstance(item.state, dict)
    ]
    approval_waits = [
        (item.decided_at - item.created_at).total_seconds() * 1000
        for item in (
            await session.scalars(
                select(ApprovalRequest).where(
                    ApprovalRequest.workflow_id.in_([execution.id for execution in executions]),
                    ApprovalRequest.decided_at.is_not(None),
                )
            )
        ).all()
        if item.decided_at is not None
    ] if executions else []
    counts = Counter(item.status for item in executions)
    failures = [
        AgentFailureRow(
            id=item.id,
            display_id=item.display_id,
            workflow_type=item.workflow_type,
            status=item.status,
            duration_ms=(
                (item.completed_at - item.started_at).total_seconds() * 1000
                if item.completed_at is not None and item.started_at is not None
                else None
            ),
            error_code=item.error_code,
            created_at=item.created_at,
        )
        for item in executions
        if item.status in {"failed", "cancelled", "timed_out", "waiting_approval"}
    ][:25]
    return AgentAnalyticsResponse(
        range_start=start,
        range_end=end,
        statuses=[
            StatusCount(status=status_name, count=count)
            for status_name, count in sorted(counts.items())
        ],
        median_duration_ms=median(durations) if durations else None,
        p95_duration_ms=_percentile(durations, 0.95),
        average_tool_calls=sum(tool_calls) / len(tool_calls) if tool_calls else None,
        average_approval_wait_ms=(
            sum(approval_waits) / len(approval_waits) if approval_waits else None
        ),
        failures=failures,
    )


async def get_rag_analytics(
    session: AsyncSession,
    *,
    user: User,
    days: int,
    outcome: str | None,
) -> RagAnalyticsResponse:
    start, end = analytics_range(days)
    filters = [
        Message.created_at >= start,
        Message.created_at <= end,
        Message.role == "assistant",
        Message.rag_outcome.is_not(None),
    ]
    if not _can_monitor_all(user):
        filters.extend(
            [
                Message.conversation_id == Conversation.id,
                Conversation.user_id == user.id,
            ]
        )
    if outcome:
        filters.append(Message.rag_outcome == outcome)
    query = select(Message).where(*filters)
    if not _can_monitor_all(user):
        query = query.join(Conversation, Conversation.id == Message.conversation_id)
    messages = list((await session.scalars(query)).all())
    message_ids = [message.id for message in messages]
    citations = list(
        (
            await session.scalars(
                select(MessageCitation)
                .join(Document, Document.id == MessageCitation.document_id)
                .where(
                    MessageCitation.message_id.in_(message_ids),
                    accessible_documents(user),
                )
            )
        ).all()
    ) if message_ids else []
    outcomes = Counter(str(message.rag_outcome) for message in messages)
    unsupported = sum(
        count
        for outcome_name, count in outcomes.items()
        if outcome_name != "answered"
    )
    latencies = [
        (message.completed_at - message.created_at).total_seconds() * 1000
        for message in messages
        if message.completed_at is not None
    ]
    return RagAnalyticsResponse(
        range_start=start,
        range_end=end,
        total_queries=len(messages),
        unsupported_count=unsupported,
        unsupported_rate=unsupported / len(messages) if messages else 0,
        median_latency_ms=median(latencies) if latencies else None,
        average_relevance=(
            sum(citation.score for citation in citations) / len(citations)
            if citations
            else None
        ),
        source_references=len(citations),
        outcomes=[
            RagOutcomeRow(outcome=outcome_name, count=count)
            for outcome_name, count in sorted(outcomes.items())
        ],
        privacy_note=(
            "Operational aggregates include only currently authorized source references and never "
            "expose query text, document names, or excerpts."
        ),
    )


async def _recent_activity(session: AsyncSession, *, user: User) -> list[ActivityItem]:
    activities: list[ActivityItem] = []
    executions = (
        await session.scalars(
            select(AgentExecution)
            .where(AgentExecution.requester_user_id == user.id)
            .order_by(AgentExecution.updated_at.desc())
            .limit(5)
        )
    ).all()
    activities.extend(
        ActivityItem(
            id=item.id,
            kind="agent",
            title=f"{item.workflow_type.replace('_', ' ').title()} workflow",
            detail=item.display_id,
            status=item.status,
            occurred_at=item.updated_at,
            href=f"/agents/{item.id}",
        )
        for item in executions
    )
    reports = (
        await session.scalars(
            select(Report)
            .where(Report.owner_user_id == user.id)
            .order_by(Report.updated_at.desc())
            .limit(5)
        )
    ).all()
    activities.extend(
        ActivityItem(
            id=item.id,
            kind="report",
            title=item.title,
            detail=item.display_id,
            status=item.status,
            occurred_at=item.updated_at,
            href=f"/reports/{item.id}",
        )
        for item in reports
    )
    return sorted(activities, key=lambda item: item.occurred_at, reverse=True)[:8]


def _permissions(user: User) -> set[str]:
    return {permission.code for permission in user.role.permissions}


def _can_monitor_all(user: User) -> bool:
    return bool(
        {PermissionCode.ANALYTICS_READ, PermissionCode.ADMIN_MANAGE}
        & _permissions(user)
    )


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * percentile)))
    return ordered[index]
