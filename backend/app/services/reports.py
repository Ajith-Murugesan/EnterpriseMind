import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.db.models import AgentExecution, Report, ReportVersion, User
from app.schemas.reports import ReportCreate


def _report_safe_value(value: object) -> object:
    if isinstance(value, dict):
        if "tool_name" in value and "result" in value:
            return _report_safe_value(value["result"])
        return {
            key: _report_safe_value(item)
            for key, item in value.items()
            if key not in {"caller_user_id", "conversation_id", "workflow_id"}
        }
    if isinstance(value, list):
        return [_report_safe_value(item) for item in value]
    return value


async def create_report(
    session: AsyncSession,
    *,
    user: User,
    payload: ReportCreate,
) -> Report:
    execution = await session.get(AgentExecution, payload.workflow_id)
    if execution is None or (
        execution.requester_user_id != user.id
        and PermissionCode.ADMIN_MANAGE not in _permissions(user)
    ):
        raise AppError(
            status_code=404,
            code="report_source_not_found",
            title="Report source was not found",
            detail="The completed workflow does not exist or is not accessible.",
        )
    if execution.status != "completed" or execution.final_output is None:
        raise AppError(
            status_code=409,
            code="report_source_incomplete",
            title="Workflow is not ready for reporting",
            detail="Only completed workflows with structured output can generate reports.",
        )
    existing = await session.scalar(
        select(Report)
        .options(selectinload(Report.versions))
        .where(
            Report.workflow_id == execution.id,
            Report.owner_user_id == user.id,
        )
    )
    if existing is not None:
        return existing
    state = execution.state
    outputs = state.get("outputs") if isinstance(state, dict) else {}
    report_output = outputs.get("report") if isinstance(outputs, dict) else None
    final_response = state.get("final_response") if isinstance(state, dict) else None
    raw_sections = (
        dict(report_output)
        if isinstance(report_output, dict)
        else {
            "title": payload.title or execution.intent or "Workflow report",
            "request": execution.request_text,
            "recommendation": final_response or "The workflow completed.",
            "result": execution.final_output,
        }
    )
    safe_sections = _report_safe_value(raw_sections)
    sections = safe_sections if isinstance(safe_sections, dict) else {"summary": safe_sections}
    evidence = state.get("evidence") if isinstance(state, dict) else []
    evidence_items = list(evidence) if isinstance(evidence, list) else []
    now = datetime.now(UTC)
    report = Report(
        display_id=f"RPT-{uuid.uuid4().hex[:8].upper()}",
        owner_user_id=user.id,
        workflow_id=execution.id,
        report_type=execution.intent or execution.workflow_type,
        title=payload.title or str(sections.get("title") or execution.intent or "Workflow report"),
        status="completed",
        current_version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(report)
    await session.flush()
    session.add(
        ReportVersion(
            report_id=report.id,
            version=1,
            source_state_version=execution.state_version,
            sections=sections,
            evidence=evidence_items,
            quality={
                "schema_valid": True,
                "evidence_records": len(evidence_items),
                "source": "completed_workflow",
            },
            created_by_user_id=user.id,
            created_at=now,
        )
    )
    await session.commit()
    return await get_report(session, user=user, report_id=report.id)


async def list_reports(
    session: AsyncSession,
    *,
    user: User,
    search: str | None,
    report_type: str | None,
    status: str | None,
) -> tuple[list[Report], int]:
    filters = []
    if not _can_monitor_all(user):
        filters.append(Report.owner_user_id == user.id)
    if search:
        filters.append(Report.title.ilike(f"%{search.strip()}%"))
    if report_type:
        filters.append(Report.report_type == report_type)
    if status:
        filters.append(Report.status == status)
    total = await session.scalar(select(func.count()).select_from(Report).where(*filters)) or 0
    items = list(
        (
            await session.scalars(
                select(Report)
                .where(*filters)
                .order_by(Report.updated_at.desc(), Report.id)
                .limit(100)
            )
        ).all()
    )
    return items, total


async def get_report(
    session: AsyncSession,
    *,
    user: User,
    report_id: str,
) -> Report:
    filters = [Report.id == report_id]
    if not _can_monitor_all(user):
        filters.append(Report.owner_user_id == user.id)
    report = await session.scalar(
        select(Report).options(selectinload(Report.versions)).where(*filters)
    )
    if report is None:
        raise AppError(
            status_code=404,
            code="report_not_found",
            title="Report was not found",
            detail="The report does not exist or is not accessible.",
        )
    return report


def _permissions(user: User) -> set[str]:
    return {permission.code for permission in user.role.permissions}


def _can_monitor_all(user: User) -> bool:
    return bool(
        {PermissionCode.ANALYTICS_READ, PermissionCode.ADMIN_MANAGE}
        & _permissions(user)
    )
