from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class GuardrailAction(StrEnum):
    ALLOW = "allow"
    SANITIZE = "sanitize"
    RESTRICT = "restrict"
    BLOCK = "block"
    REQUIRE_REVIEW = "require_review"


class GuardrailConfig(BaseModel):
    prompt_injection_detection: bool = True
    sensitive_data_redaction: bool = True
    citation_enforcement: bool = True
    unsupported_claim_handling: bool = True
    strict_tool_allowlist: bool = True
    development_trace_payloads: bool = False
    max_input_characters: int = Field(default=20000, ge=1000, le=50000)
    max_output_characters: int = Field(default=12000, ge=1000, le=30000)


class GuardrailPolicyUpdate(BaseModel):
    config: GuardrailConfig
    change_note: str = Field(min_length=3, max_length=500)
    expected_version: int = Field(ge=1)


class GuardrailPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version: int
    config: GuardrailConfig
    change_note: str
    created_by_user_id: str | None
    is_active: bool
    created_at: datetime


class GuardrailDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    policy_version: int
    boundary: str
    decision: GuardrailAction
    reason_codes: list[str]
    matched_rules: list[str]
    sanitized: bool
    workflow_id: str | None
    trace_id: str | None
    metadata_json: dict[str, object]
    created_at: datetime


class GuardrailDashboardResponse(BaseModel):
    policy: GuardrailPolicyResponse
    counts: dict[str, int]
    recent_decisions: list[GuardrailDecisionResponse]


class GuardrailEvaluationCase(BaseModel):
    name: str
    expected: GuardrailAction
    actual: GuardrailAction
    passed: bool


class GuardrailEvaluationResponse(BaseModel):
    total: int
    passed: int
    accuracy: float
    cases: list[GuardrailEvaluationCase]


class GuardrailResult(BaseModel):
    action: GuardrailAction
    content: str
    reason_codes: list[str] = Field(default_factory=list)
    matched_rules: list[str] = Field(default_factory=list)
