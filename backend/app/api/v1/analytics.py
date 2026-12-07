import csv
import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import CurrentUser, DatabaseSession, require_permission
from app.core.permissions import PermissionCode
from app.db.models import User
from app.schemas.analytics import (
    AgentAnalyticsResponse,
    LlmUsageResponse,
    OverviewResponse,
    RagAnalyticsResponse,
)
from app.services.analytics import (
    get_agent_analytics,
    get_llm_usage,
    get_overview,
    get_rag_analytics,
)

router = APIRouter()
AnalyticsUser = Annotated[
    User,
    Depends(require_permission(PermissionCode.ANALYTICS_READ)),
]


@router.get("/overview", response_model=OverviewResponse)
async def overview(
    session: DatabaseSession,
    user: CurrentUser,
) -> OverviewResponse:
    return await get_overview(session, user=user)


@router.get("/llm-usage", response_model=LlmUsageResponse)
async def llm_usage(
    session: DatabaseSession,
    user: AnalyticsUser,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
    model: Annotated[str | None, Query(max_length=120)] = None,
    status: Annotated[str | None, Query(max_length=30)] = None,
    scope: Literal["mine", "all"] = "all",
) -> LlmUsageResponse:
    return await get_llm_usage(
        session,
        user=user,
        days=days,
        model=model,
        status=status,
        scope=scope,
    )


@router.get("/agents", response_model=AgentAnalyticsResponse)
async def agent_operations(
    session: DatabaseSession,
    user: AnalyticsUser,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
    status: Annotated[str | None, Query(max_length=30)] = None,
) -> AgentAnalyticsResponse:
    return await get_agent_analytics(
        session,
        user=user,
        days=days,
        status=status,
    )


@router.get("/rag", response_model=RagAnalyticsResponse)
async def rag_operations(
    session: DatabaseSession,
    user: AnalyticsUser,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
    outcome: Annotated[str | None, Query(max_length=40)] = None,
) -> RagAnalyticsResponse:
    return await get_rag_analytics(
        session,
        user=user,
        days=days,
        outcome=outcome,
    )


@router.get("/export")
async def export_analytics(
    session: DatabaseSession,
    user: AnalyticsUser,
    view: Literal["llm", "agents", "rag"] = "llm",
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> Response:
    output = io.StringIO()
    writer = csv.writer(output)
    if view == "llm":
        data = await get_llm_usage(
            session,
            user=user,
            days=days,
            model=None,
            status=None,
            scope="all",
        )
        writer.writerow(["model", "requests", "completed", "failed", "median_latency_ms"])
        for item in data.models:
            writer.writerow(
                [
                    item.model,
                    item.requests,
                    item.completed,
                    item.failed,
                    item.median_latency_ms if item.median_latency_ms is not None else "unavailable",
                ]
            )
    elif view == "agents":
        data = await get_agent_analytics(session, user=user, days=days, status=None)
        writer.writerow(["status", "count"])
        for item in data.statuses:
            writer.writerow([item.status, item.count])
    else:
        data = await get_rag_analytics(session, user=user, days=days, outcome=None)
        writer.writerow(["outcome", "count"])
        for item in data.outcomes:
            writer.writerow([item.outcome, item.count])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{view}-analytics.csv"'},
    )
