import json
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import Report
from app.schemas.reports import (
    ReportCreate,
    ReportDetail,
    ReportListResponse,
    ReportSummary,
    ReportVersionResponse,
)
from app.services.reports import create_report, get_report, list_reports

router = APIRouter()


def _summary(report: Report) -> ReportSummary:
    return ReportSummary(
        id=report.id,
        display_id=report.display_id,
        workflow_id=report.workflow_id,
        report_type=report.report_type,
        title=report.title,
        status=report.status,
        current_version=report.current_version,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _detail(report: Report) -> ReportDetail:
    return ReportDetail(
        **_summary(report).model_dump(),
        versions=[
            ReportVersionResponse(
                id=version.id,
                version=version.version,
                source_state_version=version.source_state_version,
                sections=version.sections,
                evidence=version.evidence,
                quality=version.quality,
                created_at=version.created_at,
            )
            for version in report.versions
        ],
    )


@router.post("", response_model=ReportDetail, status_code=status.HTTP_201_CREATED)
async def generate_report(
    payload: ReportCreate,
    session: DatabaseSession,
    user: CurrentUser,
) -> ReportDetail:
    return _detail(await create_report(session, user=user, payload=payload))


@router.get("", response_model=ReportListResponse)
async def report_list(
    session: DatabaseSession,
    user: CurrentUser,
    search: Annotated[str | None, Query(max_length=200)] = None,
    report_type: Annotated[str | None, Query(max_length=50)] = None,
    report_status: Annotated[str | None, Query(alias="status", max_length=30)] = None,
) -> ReportListResponse:
    items, total = await list_reports(
        session,
        user=user,
        search=search,
        report_type=report_type,
        status=report_status,
    )
    return ReportListResponse(items=[_summary(item) for item in items], total=total)


@router.get("/{report_id}", response_model=ReportDetail)
async def report_detail(
    report_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> ReportDetail:
    return _detail(await get_report(session, user=user, report_id=report_id))


@router.get("/{report_id}/export")
async def export_report(
    report_id: str,
    session: DatabaseSession,
    user: CurrentUser,
) -> Response:
    report = await get_report(session, user=user, report_id=report_id)
    version = report.versions[-1]
    return Response(
        content=json.dumps(
            {
                "display_id": report.display_id,
                "title": report.title,
                "version": version.version,
                "sections": version.sections,
                "evidence": version.evidence,
                "quality": version.quality,
            },
            indent=2,
        ),
        media_type="application/json",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{report.display_id.lower()}-v{version.version}.json"'
            )
        },
    )
