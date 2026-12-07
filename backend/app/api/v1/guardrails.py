from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import DatabaseSession, require_permission
from app.core.permissions import PermissionCode
from app.db.models import User
from app.schemas.guardrails import (
    GuardrailDashboardResponse,
    GuardrailEvaluationResponse,
    GuardrailPolicyResponse,
    GuardrailPolicyUpdate,
)
from app.services.guardrails import (
    get_dashboard,
    rollback_policy,
    run_evaluation,
    update_policy,
)

router = APIRouter()
AdminUser = Annotated[
    User,
    Depends(require_permission(PermissionCode.ADMIN_MANAGE)),
]


@router.get("", response_model=GuardrailDashboardResponse)
async def read_guardrails(
    session: DatabaseSession,
    _user: AdminUser,
) -> GuardrailDashboardResponse:
    return await get_dashboard(session)


@router.put("/policy", response_model=GuardrailPolicyResponse)
async def save_guardrail_policy(
    payload: GuardrailPolicyUpdate,
    session: DatabaseSession,
    user: AdminUser,
) -> GuardrailPolicyResponse:
    policy = await update_policy(
        session,
        config=payload.config,
        change_note=payload.change_note,
        expected_version=payload.expected_version,
        user_id=user.id,
    )
    return GuardrailPolicyResponse.model_validate(policy)


@router.post("/policy/{version}/rollback", response_model=GuardrailPolicyResponse)
async def rollback_guardrail_policy(
    version: int,
    session: DatabaseSession,
    user: AdminUser,
) -> GuardrailPolicyResponse:
    policy = await rollback_policy(
        session,
        target_version=version,
        user_id=user.id,
    )
    return GuardrailPolicyResponse.model_validate(policy)


@router.post("/evaluate", response_model=GuardrailEvaluationResponse)
async def evaluate_guardrails(
    session: DatabaseSession,
    user: AdminUser,
) -> GuardrailEvaluationResponse:
    return await run_evaluation(session, user_id=user.id)
