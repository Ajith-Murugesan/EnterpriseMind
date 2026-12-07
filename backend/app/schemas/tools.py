from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ToolDefinitionResponse(BaseModel):
    name: str
    description: str
    version: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    permissions: list[str]
    side_effect: str
    timeout_seconds: float
    approval_policy: str


class ToolInvocationRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=8, max_length=100)
    workflow_id: str | None = Field(default=None, max_length=36)
    conversation_id: str | None = Field(default=None, max_length=36)
    remaining_tool_calls: int | None = Field(default=None, ge=0, le=100)
    recursion_depth: int = Field(default=0, ge=0, le=10)


class ToolExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trace_id: str | None
    workflow_id: str | None
    conversation_id: str | None
    caller_user_id: str | None
    tool_name: str
    tool_version: str
    side_effect: str
    status: str
    result: dict[str, Any] | None = None
    error_code: str | None
    error_detail: str | None
    approval_required: bool
    replayed: bool = False
    started_at: datetime
    completed_at: datetime | None
    duration_ms: float | None


class ToolExecutionListResponse(BaseModel):
    items: list[ToolExecutionResponse]
    total: int


class EmailDraftReadyResponse(BaseModel):
    draft_id: str
    status: str
