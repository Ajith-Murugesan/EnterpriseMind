from datetime import datetime

from pydantic import BaseModel, Field


class ReportCreate(BaseModel):
    workflow_id: str = Field(min_length=36, max_length=36)
    title: str | None = Field(default=None, min_length=3, max_length=200)


class ReportSummary(BaseModel):
    id: str
    display_id: str
    workflow_id: str | None
    report_type: str
    title: str
    status: str
    current_version: int
    created_at: datetime
    updated_at: datetime


class ReportVersionResponse(BaseModel):
    id: str
    version: int
    source_state_version: int | None
    sections: dict[str, object]
    evidence: list[dict[str, object]]
    quality: dict[str, object]
    created_at: datetime


class ReportDetail(ReportSummary):
    versions: list[ReportVersionResponse]


class ReportListResponse(BaseModel):
    items: list[ReportSummary]
    total: int

