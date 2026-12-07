from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.dependencies import DatabaseSession, require_permission
from app.core.permissions import PermissionCode
from app.db.models import User
from app.schemas.approvals import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalListResponse,
    ApprovalResponse,
    ApprovalStatus,
)
from app.services.agents import (
    prepare_agent_approval_resume,
    run_agent_execution,
)
from app.services.approvals import (
    decide_approval,
    get_approval,
    list_approvals,
)

router = APIRouter()
ApprovalReviewer = Annotated[
    User,
    Depends(require_permission(PermissionCode.APPROVAL_REVIEW)),
]


@router.get("", response_model=ApprovalListResponse)
async def approval_list(
    session: DatabaseSession,
    reviewer: ApprovalReviewer,
    scope: Literal["pending", "history", "all"] = "pending",
    approval_status: Annotated[
        ApprovalStatus | None,
        Query(alias="status"),
    ] = None,
    action_type: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> ApprovalListResponse:
    return await list_approvals(
        session,
        scope=scope,
        status=approval_status,
        action_type=action_type,
        limit=limit,
    )


@router.get("/{approval_id}", response_model=ApprovalResponse)
async def approval_detail(
    approval_id: str,
    session: DatabaseSession,
    reviewer: ApprovalReviewer,
) -> ApprovalResponse:
    return await get_approval(
        session,
        approval_id=approval_id,
        viewer=reviewer,
    )


@router.post("/{approval_id}/approve", response_model=ApprovalDecisionResponse)
async def approve(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    background_tasks: BackgroundTasks,
    session: DatabaseSession,
    reviewer: ApprovalReviewer,
) -> ApprovalDecisionResponse:
    result = await decide_approval(
        session,
        approval_id=approval_id,
        reviewer=reviewer,
        decision=payload,
        approve=True,
    )
    if result.workflow_action == "resume" and result.approval.workflow_id is not None:
        await prepare_agent_approval_resume(
            session,
            execution_id=result.approval.workflow_id,
        )
        factory = async_sessionmaker(session.bind, expire_on_commit=False)
        background_tasks.add_task(
            run_agent_execution,
            factory,
            result.approval.workflow_id,
        )
    return result


@router.post("/{approval_id}/reject", response_model=ApprovalDecisionResponse)
async def reject(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    session: DatabaseSession,
    reviewer: ApprovalReviewer,
) -> ApprovalDecisionResponse:
    return await decide_approval(
        session,
        approval_id=approval_id,
        reviewer=reviewer,
        decision=payload,
        approve=False,
    )
