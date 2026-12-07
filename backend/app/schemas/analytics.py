from datetime import datetime

from pydantic import BaseModel


class MetricValue(BaseModel):
    value: int | float | None
    unit: str
    unavailable: bool = False


class ActivityItem(BaseModel):
    id: str
    kind: str
    title: str
    detail: str
    status: str
    occurred_at: datetime
    href: str


class OverviewResponse(BaseModel):
    range_start: datetime
    range_end: datetime
    timezone: str = "UTC"
    inclusion: str
    counts: dict[str, int]
    recent_activity: list[ActivityItem]


class AnalyticsBucket(BaseModel):
    date: str
    count: int


class ModelUsageRow(BaseModel):
    model: str
    requests: int
    completed: int
    failed: int
    rate_limited: int
    median_latency_ms: float | None
    input_tokens: int | None
    output_tokens: int | None
    token_usage_available: bool


class LlmUsageResponse(BaseModel):
    range_start: datetime
    range_end: datetime
    timezone: str = "UTC"
    totals: dict[str, MetricValue]
    daily: list[AnalyticsBucket]
    models: list[ModelUsageRow]


class StatusCount(BaseModel):
    status: str
    count: int


class AgentFailureRow(BaseModel):
    id: str
    display_id: str
    workflow_type: str
    status: str
    duration_ms: float | None
    error_code: str | None
    created_at: datetime


class AgentAnalyticsResponse(BaseModel):
    range_start: datetime
    range_end: datetime
    timezone: str = "UTC"
    statuses: list[StatusCount]
    median_duration_ms: float | None
    p95_duration_ms: float | None
    average_tool_calls: float | None
    average_approval_wait_ms: float | None
    failures: list[AgentFailureRow]


class RagOutcomeRow(BaseModel):
    outcome: str
    count: int


class RagAnalyticsResponse(BaseModel):
    range_start: datetime
    range_end: datetime
    timezone: str = "UTC"
    total_queries: int
    unsupported_count: int
    unsupported_rate: float
    median_latency_ms: float | None
    average_relevance: float | None
    source_references: int
    outcomes: list[RagOutcomeRow]
    privacy_note: str


class AnalyticsExportRow(BaseModel):
    metric: str
    value: str

