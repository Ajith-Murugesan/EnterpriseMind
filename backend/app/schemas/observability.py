from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DependencyStatus(BaseModel):
    status: Literal["ok", "degraded"]
    detail: str | None = None


class OperationalMetric(BaseModel):
    name: str
    value: float
    unit: str
    status: Literal["healthy", "warning", "critical"]


class OperationalAlert(BaseModel):
    code: str
    severity: Literal["warning", "critical"]
    title: str
    detail: str
    runbook: str


class ObservabilityOverview(BaseModel):
    generated_at: datetime
    status: Literal["ok", "degraded"]
    dependencies: dict[str, DependencyStatus]
    metrics: list[OperationalMetric]
    alerts: list[OperationalAlert]
    trace_export_enabled: bool


class TraceSummary(BaseModel):
    trace_id: str
    started_at: datetime
    completed_at: datetime | None
    status: str
    model_calls: int
    tool_calls: int
    workflow_runs: int
    errors: int
    duration_ms: float | None


class ModelTraceItem(BaseModel):
    id: str
    provider: str
    model: str
    prompt_name: str | None
    prompt_version: int | None
    status: str
    usage: dict[str, object] | None
    error_code: str | None
    duration_ms: float | None
    created_at: datetime


class ToolTraceItem(BaseModel):
    id: str
    tool_name: str
    status: str
    error_code: str | None
    duration_ms: float | None
    started_at: datetime


class WorkflowTraceItem(BaseModel):
    id: str
    display_id: str
    workflow_type: str
    intent: str | None
    route: list[str]
    status: str
    current_node: str | None
    error_code: str | None
    created_at: datetime
    completed_at: datetime | None
    checkpoint_nodes: list[str] = Field(default_factory=list)


class TraceDetail(BaseModel):
    trace_id: str
    models: list[ModelTraceItem]
    tools: list[ToolTraceItem]
    workflows: list[WorkflowTraceItem]


class EvaluationMetric(BaseModel):
    name: str
    value: float
    threshold: float
    passed: bool


class EvaluationCaseResult(BaseModel):
    case_id: str
    suite: Literal["agent", "llm"]
    passed: bool
    detail: str


class EvaluationReport(BaseModel):
    dataset_version: str
    generated_at: datetime
    passed: bool
    metrics: list[EvaluationMetric]
    cases: list[EvaluationCaseResult]
