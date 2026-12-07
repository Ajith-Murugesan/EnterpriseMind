from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentExecutionStatus(StrEnum):
    STARTING = "starting"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


TERMINAL_AGENT_STATUSES = {
    AgentExecutionStatus.COMPLETED,
    AgentExecutionStatus.FAILED,
    AgentExecutionStatus.CANCELLED,
    AgentExecutionStatus.TIMED_OUT,
}


class AgentExecutionStart(BaseModel):
    request: str = Field(min_length=10, max_length=4000)
    workflow_type: Literal[
        "auto",
        "complaint_investigation",
        "order_lookup",
        "support_ticket",
    ] = "auto"
    priority: Literal["normal", "high"] = "normal"
    conversation_id: str | None = Field(default=None, min_length=36, max_length=36)

    @field_validator("request")
    @classmethod
    def normalize_request(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 10:
            raise ValueError("The workflow request must contain meaningful detail.")
        return normalized


class AgentPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: str = Field(min_length=1, max_length=80)
    complexity: Literal["simple", "multi_step"]
    route: list[str] = Field(min_length=1, max_length=10)
    required_tools: list[str] = Field(default_factory=list, max_length=10)
    approval_risk: Literal["none", "possible", "required"]
    reason: str = Field(min_length=1, max_length=500)


class AgentWorkflowState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    execution_id: str
    request: str
    requester_user_id: str
    conversation_id: str | None = None
    intent: str | None = None
    plan: AgentPlan | None = None
    cursor: int = 0
    evidence: list[dict[str, object]] = Field(default_factory=list)
    tool_results: list[dict[str, object]] = Field(default_factory=list)
    outputs: dict[str, object] = Field(default_factory=dict)
    approval: dict[str, object] | None = None
    status: AgentExecutionStatus = AgentExecutionStatus.STARTING
    errors: list[dict[str, str]] = Field(default_factory=list)
    final_response: str | None = None
    model_calls: int = 0
    tool_calls: int = 0


class AgentCheckpointResponse(BaseModel):
    id: str
    sequence: int
    node: str
    status: str
    output: dict[str, object] | None
    error_code: str | None
    error_detail: str | None
    created_at: datetime


class AgentExecutionResponse(BaseModel):
    id: str
    trace_id: str | None
    display_id: str
    requester_user_id: str | None
    conversation_id: str | None
    workflow_type: str
    request: str
    priority: str
    intent: str | None
    route: list[str]
    route_reason: str | None
    status: AgentExecutionStatus
    current_node: str | None
    state_version: int
    state: AgentWorkflowState
    final_output: dict[str, object] | None
    error_code: str | None
    error_detail: str | None
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    updated_at: datetime
    completed_at: datetime | None
    checkpoints: list[AgentCheckpointResponse] = Field(default_factory=list)


class AgentExecutionSummary(BaseModel):
    id: str
    trace_id: str | None
    display_id: str
    workflow_type: str
    request: str
    intent: str | None
    route: list[str]
    status: AgentExecutionStatus
    current_node: str | None
    created_at: datetime
    completed_at: datetime | None
    duration_ms: float | None


class AgentExecutionListResponse(BaseModel):
    items: list[AgentExecutionSummary]
    total: int
