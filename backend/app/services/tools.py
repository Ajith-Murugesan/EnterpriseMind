import asyncio
import json
import logging
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.context import current_trace_id
from app.core.errors import AppError
from app.core.metrics import TOOL_CALLS
from app.core.permissions import PermissionCode
from app.db.models import Conversation, ToolExecution, User
from app.schemas.guardrails import GuardrailAction
from app.schemas.tools import ToolExecutionResponse
from app.services.guardrails import evaluate_text
from app.tools.registry import ToolRegistry
from app.tools.types import (
    ApprovalPolicy,
    SideEffectClass,
    ToolDefinition,
    ToolError,
    ToolExecutionContext,
    ToolExecutionStatus,
)

logger = logging.getLogger(__name__)
REDACTED = "[REDACTED]"
RESTRICTED_KEYS = {
    "password",
    "secret",
    "token",
    "contact_email",
    "contact_phone",
    "email",
    "phone",
    "address",
    "body",
}


async def invoke_tool(
    session: AsyncSession,
    *,
    registry: ToolRegistry,
    tool_name: str,
    raw_arguments: dict[str, Any],
    user: User,
    idempotency_key: str,
    workflow_id: str | None,
    conversation_id: str | None,
    remaining_tool_calls: int,
    recursion_depth: int,
) -> ToolExecutionResponse:
    definition = registry.get(tool_name)
    if definition is None:
        raise AppError(
            status_code=404,
            code="tool_not_found",
            title="Tool was not found",
            detail="The requested tool is disabled or does not exist.",
        )

    if definition.side_effect == SideEffectClass.WRITE:
        existing = await session.scalar(
            select(ToolExecution).where(
                ToolExecution.caller_user_id == user.id,
                ToolExecution.tool_name == tool_name,
                ToolExecution.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return _execution_response(
                existing,
                result=existing.sanitized_result,
                replayed=True,
            )

    execution = ToolExecution(
        trace_id=current_trace_id(),
        workflow_id=workflow_id,
        conversation_id=conversation_id,
        caller_user_id=user.id,
        tool_name=definition.name,
        tool_version=definition.version,
        side_effect=definition.side_effect,
        status=ToolExecutionStatus.RUNNING,
        sanitized_arguments=redact_payload(raw_arguments),
        sanitized_result=None,
        error_code=None,
        error_detail=None,
        idempotency_key=(
            idempotency_key if definition.side_effect == SideEffectClass.WRITE else None
        ),
        approval_required=False,
        approved_by_user_id=None,
        started_at=datetime.now(UTC),
        completed_at=None,
        duration_ms=None,
    )
    session.add(execution)
    await session.commit()
    await session.refresh(execution)

    error = await _validate_invocation(
        session,
        definition=definition,
        execution=execution,
        raw_arguments=raw_arguments,
        user=user,
        conversation_id=conversation_id,
        remaining_tool_calls=remaining_tool_calls,
        recursion_depth=recursion_depth,
    )
    if error is not None:
        return error

    arguments = definition.input_model.model_validate(raw_arguments)
    if _requires_approval(definition, arguments):
        response = await _finish_execution(
            session,
            execution=execution,
            status=ToolExecutionStatus.AWAITING_APPROVAL,
            approval_required=True,
        )
        from app.services.approvals import create_approval_request

        await create_approval_request(
            session,
            execution=execution,
            definition=definition,
            requester=user,
            raw_arguments=raw_arguments,
        )
        return response

    return await _run_handler(
        session,
        definition=definition,
        execution=execution,
        arguments=arguments,
        user=user,
        idempotency_key=idempotency_key,
        workflow_id=workflow_id,
        conversation_id=conversation_id,
        remaining_tool_calls=remaining_tool_calls,
        recursion_depth=recursion_depth,
    )


async def resume_tool_execution(
    session: AsyncSession,
    *,
    registry: ToolRegistry,
    execution_id: str,
    reviewer: User,
) -> ToolExecutionResponse:
    execution = await session.get(ToolExecution, execution_id)
    if execution is None or execution.status != ToolExecutionStatus.AWAITING_APPROVAL:
        raise AppError(
            status_code=404,
            code="approval_execution_not_found",
            title="Approval request was not found",
            detail="The requested pending tool execution does not exist.",
        )
    if execution.caller_user_id == reviewer.id:
        raise AppError(
            status_code=409,
            code="self_approval_forbidden",
            title="Self-approval is not allowed",
            detail="A different authorized reviewer must approve this tool execution.",
        )
    definition = registry.get(execution.tool_name)
    caller = (
        await session.get(User, execution.caller_user_id)
        if execution.caller_user_id is not None
        else None
    )
    if definition is None or caller is None:
        raise AppError(
            status_code=409,
            code="approval_execution_invalid",
            title="Approval cannot continue",
            detail="The tool or original caller is no longer available.",
        )
    arguments = definition.input_model.model_validate(execution.sanitized_arguments)
    execution.status = ToolExecutionStatus.RUNNING
    execution.approved_by_user_id = reviewer.id
    await session.commit()
    return await _run_handler(
        session,
        definition=definition,
        execution=execution,
        arguments=arguments,
        user=caller,
        idempotency_key=execution.idempotency_key or execution.id,
        workflow_id=execution.workflow_id,
        conversation_id=execution.conversation_id,
        remaining_tool_calls=get_settings().tool_max_calls_per_workflow,
        recursion_depth=0,
    )


async def list_tool_executions(
    session: AsyncSession,
    *,
    user: User,
    workflow_id: str | None,
    limit: int,
) -> tuple[list[ToolExecution], int]:
    permissions = {item.code for item in user.role.permissions}
    filters = []
    if (
        PermissionCode.APPROVAL_REVIEW not in permissions
        and PermissionCode.ADMIN_MANAGE not in permissions
    ):
        filters.append(ToolExecution.caller_user_id == user.id)
    if workflow_id:
        filters.append(ToolExecution.workflow_id == workflow_id)
    total = (
        await session.scalar(
            select(func.count()).select_from(ToolExecution).where(*filters)
        )
        or 0
    )
    records = (
        await session.scalars(
            select(ToolExecution)
            .where(*filters)
            .order_by(ToolExecution.started_at.desc(), ToolExecution.id)
            .limit(limit)
        )
    ).all()
    return list(records), total


async def _validate_invocation(
    session: AsyncSession,
    *,
    definition: ToolDefinition,
    execution: ToolExecution,
    raw_arguments: dict[str, Any],
    user: User,
    conversation_id: str | None,
    remaining_tool_calls: int,
    recursion_depth: int,
) -> ToolExecutionResponse | None:
    permissions = {item.code for item in user.role.permissions}
    required = {item.value for item in definition.permissions}
    if not required.issubset(permissions):
        return await _finish_execution(
            session,
            execution=execution,
            status=ToolExecutionStatus.BLOCKED,
            error_code="tool_permission_denied",
            error_detail="The caller is not authorized to execute this tool.",
        )
    settings = get_settings()
    if remaining_tool_calls <= 0:
        return await _finish_execution(
            session,
            execution=execution,
            status=ToolExecutionStatus.BLOCKED,
            error_code="tool_budget_exhausted",
            error_detail="The workflow tool-call budget is exhausted.",
        )
    if recursion_depth > settings.tool_max_recursion_depth:
        return await _finish_execution(
            session,
            execution=execution,
            status=ToolExecutionStatus.BLOCKED,
            error_code="tool_recursion_blocked",
            error_detail="The tool recursion depth exceeds the configured limit.",
        )
    guardrail = await evaluate_text(
        session,
        boundary="tool_input",
        content=json.dumps(raw_arguments, sort_keys=True, default=str),
        user_id=user.id,
        workflow_id=execution.workflow_id,
        metadata={"tool_name": definition.name},
    )
    if guardrail.action in {GuardrailAction.BLOCK, GuardrailAction.RESTRICT}:
        return await _finish_execution(
            session,
            execution=execution,
            status=ToolExecutionStatus.BLOCKED,
            error_code=guardrail.reason_codes[0],
            error_detail="The tool request was blocked by the active safety policy.",
        )
    if conversation_id:
        owned = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user.id,
            )
        )
        if owned is None:
            return await _finish_execution(
                session,
                execution=execution,
                status=ToolExecutionStatus.BLOCKED,
                error_code="conversation_scope_invalid",
                error_detail="The conversation does not exist or is not owned by the caller.",
            )
    try:
        definition.input_model.model_validate(raw_arguments)
    except ValidationError as error:
        return await _finish_execution(
            session,
            execution=execution,
            status=ToolExecutionStatus.FAILED,
            error_code="tool_arguments_invalid",
            error_detail=str(error)[:500],
        )
    return None


async def _run_handler(
    session: AsyncSession,
    *,
    definition: ToolDefinition,
    execution: ToolExecution,
    arguments,
    user: User,
    idempotency_key: str,
    workflow_id: str | None,
    conversation_id: str | None,
    remaining_tool_calls: int,
    recursion_depth: int,
) -> ToolExecutionResponse:
    execution_id = execution.id
    context = ToolExecutionContext(
        session=session,
        user=user,
        workflow_id=workflow_id,
        conversation_id=conversation_id,
        idempotency_key=idempotency_key,
        remaining_tool_calls=remaining_tool_calls - 1,
        recursion_depth=recursion_depth + 1,
    )
    started = perf_counter()
    try:
        async with asyncio.timeout(definition.timeout_seconds):
            output = await definition.handler(context, arguments)
        return await _finish_execution(
            session,
            execution=execution,
            status=ToolExecutionStatus.COMPLETED,
            result=output.model_dump(mode="json"),
            duration_ms=(perf_counter() - started) * 1000,
        )
    except TimeoutError:
        await session.rollback()
        return await _finish_execution_by_id(
            session,
            execution_id=execution_id,
            status=ToolExecutionStatus.TIMED_OUT,
            error_code="tool_timeout",
            error_detail="The tool exceeded its configured timeout.",
            duration_ms=(perf_counter() - started) * 1000,
        )
    except ToolError as error:
        await session.rollback()
        return await _finish_execution_by_id(
            session,
            execution_id=execution_id,
            status=error.status,
            error_code=error.code,
            error_detail=error.detail,
            duration_ms=(perf_counter() - started) * 1000,
        )
    except asyncio.CancelledError:
        await session.rollback()
        await _finish_execution_by_id(
            session,
            execution_id=execution_id,
            status=ToolExecutionStatus.FAILED,
            error_code="tool_cancelled",
            error_detail="The tool execution was cancelled.",
            duration_ms=(perf_counter() - started) * 1000,
        )
        raise
    except Exception:
        await session.rollback()
        logger.exception("tool_execution_failed", extra={"tool_name": definition.name})
        await _finish_execution_by_id(
            session,
            execution_id=execution_id,
            status=ToolExecutionStatus.FAILED,
            error_code="tool_execution_failed",
            error_detail="The tool failed unexpectedly.",
            duration_ms=(perf_counter() - started) * 1000,
        )
        raise


async def _finish_execution_by_id(
    session: AsyncSession,
    *,
    execution_id: str,
    status: ToolExecutionStatus,
    error_code: str | None = None,
    error_detail: str | None = None,
    duration_ms: float | None = None,
) -> ToolExecutionResponse:
    execution = await session.get(ToolExecution, execution_id)
    if execution is None:
        raise RuntimeError("Tool execution audit record was not found.")
    return await _finish_execution(
        session,
        execution=execution,
        status=status,
        error_code=error_code,
        error_detail=error_detail,
        duration_ms=duration_ms,
    )


async def _finish_execution(
    session: AsyncSession,
    *,
    execution: ToolExecution,
    status: ToolExecutionStatus,
    result: dict[str, Any] | None = None,
    error_code: str | None = None,
    error_detail: str | None = None,
    approval_required: bool | None = None,
    duration_ms: float | None = None,
) -> ToolExecutionResponse:
    execution.status = status
    execution.sanitized_result = redact_payload(result) if result is not None else None
    execution.error_code = error_code
    execution.error_detail = error_detail
    if approval_required is not None:
        execution.approval_required = approval_required
    if status != ToolExecutionStatus.AWAITING_APPROVAL:
        execution.completed_at = datetime.now(UTC)
        TOOL_CALLS.labels(tool=execution.tool_name, status=status).inc()
    execution.duration_ms = duration_ms
    await session.commit()
    await session.refresh(execution)
    return _execution_response(execution, result=result)


def _requires_approval(definition: ToolDefinition, arguments) -> bool:
    if definition.approval_policy == ApprovalPolicy.ALWAYS:
        return True
    if definition.approval_policy == ApprovalPolicy.CONDITIONAL:
        assert definition.approval_predicate is not None
        return definition.approval_predicate(arguments)
    return False


def _execution_response(
    execution: ToolExecution,
    *,
    result: dict[str, Any] | None,
    replayed: bool = False,
) -> ToolExecutionResponse:
    return ToolExecutionResponse(
        id=execution.id,
        trace_id=execution.trace_id,
        workflow_id=execution.workflow_id,
        conversation_id=execution.conversation_id,
        caller_user_id=execution.caller_user_id,
        tool_name=execution.tool_name,
        tool_version=execution.tool_version,
        side_effect=execution.side_effect,
        status=execution.status,
        result=result,
        error_code=execution.error_code,
        error_detail=execution.error_detail,
        approval_required=execution.approval_required,
        replayed=replayed,
        started_at=execution.started_at,
        completed_at=execution.completed_at,
        duration_ms=execution.duration_ms,
    )


def redact_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: REDACTED if key.casefold() in RESTRICTED_KEYS else redact_payload(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_payload(item) for item in value]
    if isinstance(value, str) and len(value) > 4000:
        return f"{value[:4000]}…"
    return value
