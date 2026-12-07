from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    EXECUTED = "executed"
    FAILED = "failed"


class ApprovalEventType(StrEnum):
    REQUESTED = "requested"
    VIEWED = "viewed"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    EXECUTED = "executed"
    FAILED = "failed"


class ApprovalDecisionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)
    expected_version: int = Field(ge=1)


class ApprovalEventResponse(BaseModel):
    id: str
    event_type: ApprovalEventType
    actor_user_id: str | None
    actor_name: str
    detail: dict[str, object]
    created_at: datetime


class ApprovalResponse(BaseModel):
    id: str
    display_id: str
    workflow_id: str | None
    tool_execution_id: str | None
    action_type: str
    action_description: str
    sanitized_payload: dict[str, object]
    requester_user_id: str | None
    requester_name: str
    risk_level: str
    requires_separation: bool
    status: ApprovalStatus
    version: int
    expires_at: datetime
    decision_by_user_id: str | None
    decision_by_name: str | None
    decision_comment: str | None
    decided_at: datetime | None
    executed_at: datetime | None
    failure_code: str | None
    failure_detail: str | None
    created_at: datetime
    updated_at: datetime
    events: list[ApprovalEventResponse] = Field(default_factory=list)


class ApprovalSummary(BaseModel):
    id: str
    display_id: str
    workflow_id: str | None
    action_type: str
    action_description: str
    requester_name: str
    risk_level: str
    status: ApprovalStatus
    version: int
    expires_at: datetime
    decision_by_name: str | None
    created_at: datetime
    decided_at: datetime | None


class ApprovalListResponse(BaseModel):
    items: list[ApprovalSummary]
    total: int


class ApprovalDecisionResponse(BaseModel):
    approval: ApprovalResponse
    workflow_action: Literal["none", "resume", "terminate"]
