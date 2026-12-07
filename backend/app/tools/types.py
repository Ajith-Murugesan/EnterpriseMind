from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import PermissionCode
from app.db.models import User


class SideEffectClass(StrEnum):
    READ = "read"
    WRITE = "write"


class ApprovalPolicy(StrEnum):
    NEVER = "never"
    CONDITIONAL = "conditional"
    ALWAYS = "always"


class ToolExecutionStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    TIMED_OUT = "timed_out"
    AWAITING_APPROVAL = "awaiting_approval"


class ToolError(Exception):
    def __init__(
        self,
        *,
        code: str,
        detail: str,
        status: ToolExecutionStatus = ToolExecutionStatus.FAILED,
    ) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class ToolExecutionContext:
    session: AsyncSession
    user: User
    workflow_id: str | None
    conversation_id: str | None
    idempotency_key: str
    remaining_tool_calls: int
    recursion_depth: int


@dataclass(frozen=True)
class ToolDefinition[InputModel: BaseModel, OutputModel: BaseModel]:
    name: str
    description: str
    version: str
    input_model: type[InputModel]
    output_model: type[OutputModel]
    handler: Callable[[ToolExecutionContext, InputModel], Awaitable[OutputModel]]
    permissions: frozenset[PermissionCode]
    side_effect: SideEffectClass
    timeout_seconds: float
    approval_policy: ApprovalPolicy
    approval_predicate: Callable[[InputModel], bool] | None = None
    enabled: bool = True
