from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import DatabaseSession, require_permission
from app.core.errors import AppError
from app.core.metrics import prometheus_payload
from app.core.permissions import PermissionCode
from app.db.models import User
from app.schemas.observability import (
    EvaluationReport,
    ObservabilityOverview,
    TraceDetail,
    TraceSummary,
)
from app.services.observability import (
    list_traces,
    observability_overview,
    run_deterministic_evaluation,
    trace_detail,
)

router = APIRouter()
Operator = Annotated[User, Depends(require_permission(PermissionCode.ADMIN_MANAGE))]


@router.get("/overview", response_model=ObservabilityOverview)
async def read_overview(
    session: DatabaseSession,
    _: Operator,
) -> ObservabilityOverview:
    return await observability_overview(session)


@router.get("/traces", response_model=list[TraceSummary])
async def read_traces(
    session: DatabaseSession,
    _: Operator,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[TraceSummary]:
    return await list_traces(session, limit=limit)


@router.get("/traces/{trace_id}", response_model=TraceDetail)
async def read_trace(
    trace_id: str,
    session: DatabaseSession,
    _: Operator,
) -> TraceDetail:
    detail = await trace_detail(session, trace_id)
    if detail is None:
        raise AppError(
            status_code=404,
            code="trace_not_found",
            title="Trace was not found",
            detail="The requested observability trace does not exist.",
        )
    return detail


@router.get("/evaluation", response_model=EvaluationReport)
async def read_evaluation(_: Operator) -> EvaluationReport:
    return await run_deterministic_evaluation()


@router.get("/metrics", response_class=Response)
async def read_metrics(_: Operator) -> Response:
    payload, content_type = prometheus_payload()
    return Response(content=payload, headers={"Content-Type": content_type})
