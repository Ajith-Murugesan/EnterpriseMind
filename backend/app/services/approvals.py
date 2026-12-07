import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import (
    AgentExecution,
    ApprovalEvent,
    ApprovalRequest,
    ToolExecution,
    User,
)
from app.schemas.approvals import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalEventResponse,
    ApprovalEventType,
    ApprovalListResponse,
    ApprovalResponse,
    ApprovalStatus,
    ApprovalSummary,
)
from app.services.tools import redact_payload
from app.tools.registry import get_tool_registry
from app.tools.types import ApprovalPolicy, ToolDefinition, ToolExecutionStatus

logger = logging.getLogger(__name__)


async def create_approval_request(
    session: AsyncSession,
    *,
    execution: ToolExecution,
    definition: ToolDefinition,
    requester: User,
    raw_arguments: dict[str, object],
) -> ApprovalRequest:
    existing = await session.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.tool_execution_id == execution.id
        )
    )
    if existing is not None:
        return existing
    now = datetime.now(UTC)
    sanitized_payload = redact_payload(raw_arguments)
    approval = ApprovalRequest(
        display_id=f"APR-{uuid.uuid4().hex[:8].upper()}",
        workflow_id=execution.workflow_id,
        tool_execution_id=execution.id,
        action_type=definition.name,
        action_description=definition.description,
        payload_hash=payload_hash(sanitized_payload),
        sanitized_payload=sanitized_payload,
        requester_user_id=requester.id,
        requester_name=requester.full_name,
        risk_level=_risk_level(definition, raw_arguments),
        requires_separation=True,
        status=ApprovalStatus.PENDING,
        version=1,
        expires_at=now + timedelta(minutes=get_settings().approval_expiry_minutes),
        decision_by_user_id=None,
        decision_by_name=None,
        decision_comment=None,
        decided_at=None,
        executed_at=None,
        failure_code=None,
        failure_detail=None,
        created_at=now,
        updated_at=now,
    )
    session.add(approval)
    await session.flush()
    session.add(
        _event(
            approval,
            event_type=ApprovalEventType.REQUESTED,
            actor=requester,
            detail={
                "action_type": definition.name,
                "payload_hash": approval.payload_hash,
                "expires_at": approval.expires_at.isoformat(),
            },
        )
    )
    await session.commit()
    await session.refresh(approval)
    return approval


async def list_approvals(
    session: AsyncSession,
    *,
    scope: str,
    status: ApprovalStatus | None,
    action_type: str | None,
    limit: int,
) -> ApprovalListResponse:
    await expire_pending_approvals(session)
    filters = []
    if scope == "pending":
        filters.append(ApprovalRequest.status == ApprovalStatus.PENDING)
    elif scope == "history":
        filters.append(ApprovalRequest.status != ApprovalStatus.PENDING)
    if status is not None:
        filters.append(ApprovalRequest.status == status)
    if action_type is not None:
        filters.append(ApprovalRequest.action_type == action_type)
    total = (
        await session.scalar(
            select(func.count()).select_from(ApprovalRequest).where(*filters)
        )
        or 0
    )
    records = (
        await session.scalars(
            select(ApprovalRequest)
            .where(*filters)
            .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id)
            .limit(limit)
        )
    ).all()
    return ApprovalListResponse(
        items=[_summary(record) for record in records],
        total=total,
    )


async def get_approval(
    session: AsyncSession,
    *,
    approval_id: str,
    viewer: User,
    record_view: bool = True,
) -> ApprovalResponse:
    await expire_pending_approvals(session, approval_id=approval_id)
    approval = await _approval_with_events(session, approval_id)
    if approval is None:
        raise _not_found()
    if record_view:
        session.add(
            _event(
                approval,
                event_type=ApprovalEventType.VIEWED,
                actor=viewer,
                detail={"status": approval.status},
            )
        )
        await session.commit()
        approval = await _approval_with_events(session, approval_id)
        assert approval is not None
    return _response(approval)


async def decide_approval(
    session: AsyncSession,
    *,
    approval_id: str,
    reviewer: User,
    decision: ApprovalDecisionRequest,
    approve: bool,
) -> ApprovalDecisionResponse:
    approval = await session.scalar(
        select(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id)
        .with_for_update()
    )
    if approval is None:
        raise _not_found()
    if approval.status == ApprovalStatus.PENDING and _as_utc(
        approval.expires_at
    ) <= datetime.now(UTC):
        await _expire_approval(session, approval)
        raise _decision_conflict("The approval has expired.")
    if approval.status != ApprovalStatus.PENDING:
        raise _decision_conflict("The approval has already received a final decision.")
    if approval.version != decision.expected_version:
        raise AppError(
            status_code=409,
            code="approval_version_conflict",
            title="Approval was updated",
            detail="Refresh the approval before submitting a decision.",
        )
    if approval.requires_separation and approval.requester_user_id == reviewer.id:
        raise AppError(
            status_code=409,
            code="self_approval_forbidden",
            title="Self-approval is not allowed",
            detail="A different authorized reviewer must decide this approval.",
        )

    if not approve:
        await _reject_approval(session, approval, reviewer, decision.comment)
        refreshed = await _approval_with_events(session, approval.id)
        assert refreshed is not None
        return ApprovalDecisionResponse(
            approval=_response(refreshed),
            workflow_action="terminate" if approval.workflow_id else "none",
        )

    tool_execution = (
        await session.get(ToolExecution, approval.tool_execution_id)
        if approval.tool_execution_id is not None
        else None
    )
    if tool_execution is None or tool_execution.status != ToolExecutionStatus.AWAITING_APPROVAL:
        await _mark_failed(
            session,
            approval,
            actor=reviewer,
            code="approved_action_unavailable",
            detail="The exact proposed action is no longer available.",
        )
        raise _decision_conflict("The proposed action is no longer available.")
    if payload_hash(tool_execution.sanitized_arguments) != approval.payload_hash:
        await _mark_failed(
            session,
            approval,
            actor=reviewer,
            code="approved_payload_changed",
            detail="The action payload no longer matches the reviewed payload.",
        )
        raise AppError(
            status_code=409,
            code="approved_payload_changed",
            title="Approved payload changed",
            detail="The proposed action changed after review and cannot execute.",
        )

    now = datetime.now(UTC)
    approval.status = ApprovalStatus.APPROVED
    approval.version += 1
    approval.decision_by_user_id = reviewer.id
    approval.decision_by_name = reviewer.full_name
    approval.decision_comment = decision.comment
    approval.decided_at = now
    approval.updated_at = now
    session.add(
        _event(
            approval,
            event_type=ApprovalEventType.APPROVED,
            actor=reviewer,
            detail={"comment": decision.comment or ""},
        )
    )
    await session.commit()

    from app.services.tools import resume_tool_execution

    try:
        tool_result = await resume_tool_execution(
            session,
            registry=get_tool_registry(),
            execution_id=tool_execution.id,
            reviewer=reviewer,
        )
    except Exception:
        logger.exception(
            "approved_action_execution_failed",
            extra={"approval_id": approval.id},
        )
        await session.rollback()
        approval = await session.get(ApprovalRequest, approval.id)
        if approval is not None:
            await _mark_failed(
                session,
                approval,
                actor=reviewer,
                code="approved_action_failed",
                detail="The approved action failed during execution.",
            )
        raise

    approval = await session.get(ApprovalRequest, approval.id)
    assert approval is not None
    if tool_result.status == ToolExecutionStatus.COMPLETED:
        approval.status = ApprovalStatus.EXECUTED
        approval.executed_at = datetime.now(UTC)
        approval.updated_at = approval.executed_at
        approval.version += 1
        session.add(
            _event(
                approval,
                event_type=ApprovalEventType.EXECUTED,
                actor=reviewer,
                detail={"tool_execution_id": tool_execution.id},
            )
        )
    else:
        await _mark_failed(
            session,
            approval,
            actor=reviewer,
            code=tool_result.error_code or "approved_action_failed",
            detail=tool_result.error_detail or "The approved action did not complete.",
        )
    await session.commit()
    refreshed = await _approval_with_events(session, approval.id)
    assert refreshed is not None
    return ApprovalDecisionResponse(
        approval=_response(refreshed),
        workflow_action=(
            "resume"
            if approval.workflow_id and approval.status == ApprovalStatus.EXECUTED
            else "terminate"
            if approval.workflow_id
            else "none"
        ),
    )


async def pending_approval_for_tool(
    session: AsyncSession,
    *,
    execution_id: str,
) -> ApprovalRequest:
    approval = await session.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.tool_execution_id == execution_id,
            ApprovalRequest.status == ApprovalStatus.PENDING,
        )
    )
    if approval is None:
        raise _not_found()
    return approval


async def expire_pending_approvals(
    session: AsyncSession,
    *,
    approval_id: str | None = None,
) -> None:
    filters = [
        ApprovalRequest.status == ApprovalStatus.PENDING,
        ApprovalRequest.expires_at <= datetime.now(UTC),
    ]
    if approval_id is not None:
        filters.append(ApprovalRequest.id == approval_id)
    approvals = list(await session.scalars(select(ApprovalRequest).where(*filters)))
    for approval in approvals:
        await _expire_approval(session, approval, commit=False)
    if approvals:
        await session.commit()


async def cancel_workflow_approvals(
    session: AsyncSession,
    *,
    workflow_id: str,
    actor: User,
) -> None:
    approvals = list(
        await session.scalars(
            select(ApprovalRequest).where(
                ApprovalRequest.workflow_id == workflow_id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
        )
    )
    now = datetime.now(UTC)
    for approval in approvals:
        approval.status = ApprovalStatus.CANCELLED
        approval.version += 1
        approval.updated_at = now
        tool = (
            await session.get(ToolExecution, approval.tool_execution_id)
            if approval.tool_execution_id
            else None
        )
        if tool is not None and tool.status == ToolExecutionStatus.AWAITING_APPROVAL:
            _block_tool(tool, code="approval_cancelled", detail="The workflow was cancelled.")
        session.add(
            _event(
                approval,
                event_type=ApprovalEventType.CANCELLED,
                actor=actor,
                detail={"workflow_id": workflow_id},
            )
        )
    if approvals:
        await session.commit()


def payload_hash(payload: object) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _reject_approval(
    session: AsyncSession,
    approval: ApprovalRequest,
    reviewer: User,
    comment: str | None,
) -> None:
    now = datetime.now(UTC)
    approval.status = ApprovalStatus.REJECTED
    approval.version += 1
    approval.decision_by_user_id = reviewer.id
    approval.decision_by_name = reviewer.full_name
    approval.decision_comment = comment
    approval.decided_at = now
    approval.updated_at = now
    tool = (
        await session.get(ToolExecution, approval.tool_execution_id)
        if approval.tool_execution_id
        else None
    )
    if tool is not None and tool.status == ToolExecutionStatus.AWAITING_APPROVAL:
        _block_tool(tool, code="approval_rejected", detail="The proposed action was rejected.")
    await _terminate_workflow(
        session,
        workflow_id=approval.workflow_id,
        code="approval_rejected",
        detail="A reviewer rejected the proposed action.",
    )
    session.add(
        _event(
            approval,
            event_type=ApprovalEventType.REJECTED,
            actor=reviewer,
            detail={"comment": comment or ""},
        )
    )
    await session.commit()


async def _expire_approval(
    session: AsyncSession,
    approval: ApprovalRequest,
    *,
    commit: bool = True,
) -> None:
    now = datetime.now(UTC)
    approval.status = ApprovalStatus.EXPIRED
    approval.version += 1
    approval.updated_at = now
    tool = (
        await session.get(ToolExecution, approval.tool_execution_id)
        if approval.tool_execution_id
        else None
    )
    if tool is not None and tool.status == ToolExecutionStatus.AWAITING_APPROVAL:
        _block_tool(tool, code="approval_expired", detail="The approval request expired.")
    await _terminate_workflow(
        session,
        workflow_id=approval.workflow_id,
        code="approval_expired",
        detail="The approval expired before a decision.",
    )
    session.add(
        ApprovalEvent(
            approval_id=approval.id,
            event_type=ApprovalEventType.EXPIRED,
            actor_user_id=None,
            actor_name="System",
            detail={"expired_at": approval.expires_at.isoformat()},
            created_at=now,
        )
    )
    if commit:
        await session.commit()


async def _terminate_workflow(
    session: AsyncSession,
    *,
    workflow_id: str | None,
    code: str,
    detail: str,
) -> None:
    if workflow_id is None:
        return
    execution = await session.get(AgentExecution, workflow_id)
    if execution is None or execution.status != "waiting_approval":
        return
    execution.status = "failed"
    execution.error_code = code
    execution.error_detail = detail
    execution.updated_at = datetime.now(UTC)
    execution.completed_at = execution.updated_at
    state = dict(execution.state)
    state["status"] = "failed"
    errors = list(state.get("errors", []))
    errors.append({"code": code, "detail": detail})
    state["errors"] = errors
    execution.state = state


async def _mark_failed(
    session: AsyncSession,
    approval: ApprovalRequest,
    *,
    actor: User,
    code: str,
    detail: str,
) -> None:
    approval.status = ApprovalStatus.FAILED
    approval.failure_code = code
    approval.failure_detail = detail
    approval.version += 1
    approval.updated_at = datetime.now(UTC)
    session.add(
        _event(
            approval,
            event_type=ApprovalEventType.FAILED,
            actor=actor,
            detail={"code": code, "detail": detail},
        )
    )
    await session.commit()


def _block_tool(tool: ToolExecution, *, code: str, detail: str) -> None:
    tool.status = ToolExecutionStatus.BLOCKED
    tool.error_code = code
    tool.error_detail = detail
    tool.completed_at = datetime.now(UTC)


def _event(
    approval: ApprovalRequest,
    *,
    event_type: ApprovalEventType,
    actor: User,
    detail: dict[str, object],
) -> ApprovalEvent:
    return ApprovalEvent(
        approval_id=approval.id,
        event_type=event_type,
        actor_user_id=actor.id,
        actor_name=actor.full_name,
        detail=redact_payload(detail),
        created_at=datetime.now(UTC),
    )


def _risk_level(
    definition: ToolDefinition,
    arguments: dict[str, object],
) -> str:
    priority = str(arguments.get("priority", "")).upper()
    if definition.approval_policy == ApprovalPolicy.ALWAYS or priority == "URGENT":
        return "high"
    return "medium"


async def _approval_with_events(
    session: AsyncSession,
    approval_id: str,
) -> ApprovalRequest | None:
    return await session.scalar(
        select(ApprovalRequest)
        .options(selectinload(ApprovalRequest.events))
        .execution_options(populate_existing=True)
        .where(ApprovalRequest.id == approval_id)
    )


def _summary(approval: ApprovalRequest) -> ApprovalSummary:
    return ApprovalSummary(
        id=approval.id,
        display_id=approval.display_id,
        workflow_id=approval.workflow_id,
        action_type=approval.action_type,
        action_description=approval.action_description,
        requester_name=approval.requester_name,
        risk_level=approval.risk_level,
        status=approval.status,
        version=approval.version,
        expires_at=approval.expires_at,
        decision_by_name=approval.decision_by_name,
        created_at=approval.created_at,
        decided_at=approval.decided_at,
    )


def _response(approval: ApprovalRequest) -> ApprovalResponse:
    return ApprovalResponse(
        **_summary(approval).model_dump(),
        tool_execution_id=approval.tool_execution_id,
        sanitized_payload=approval.sanitized_payload,
        requester_user_id=approval.requester_user_id,
        requires_separation=approval.requires_separation,
        decision_by_user_id=approval.decision_by_user_id,
        decision_comment=approval.decision_comment,
        executed_at=approval.executed_at,
        failure_code=approval.failure_code,
        failure_detail=approval.failure_detail,
        updated_at=approval.updated_at,
        events=[
            ApprovalEventResponse(
                id=event.id,
                event_type=event.event_type,
                actor_user_id=event.actor_user_id,
                actor_name=event.actor_name,
                detail=event.detail,
                created_at=event.created_at,
            )
            for event in approval.events
        ],
    )


def _not_found() -> AppError:
    return AppError(
        status_code=404,
        code="approval_not_found",
        title="Approval was not found",
        detail="The requested approval does not exist.",
    )


def _decision_conflict(detail: str) -> AppError:
    return AppError(
        status_code=409,
        code="approval_decision_conflict",
        title="Approval decision is no longer available",
        detail=detail,
    )
