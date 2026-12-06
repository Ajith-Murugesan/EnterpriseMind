from typing import Literal

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.schemas.health import ComponentHealth, HealthResponse

router = APIRouter()


@router.get(
    "/live",
    response_model=HealthResponse,
    summary="Liveness probe",
)
async def liveness(request: Request) -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        request_id=request.state.request_id,
        components={"api": ComponentHealth(status="ok")},
    )


@router.get(
    "/ready",
    response_model=HealthResponse,
    summary="Readiness probe",
)
async def readiness(request: Request) -> HealthResponse:
    settings = get_settings()
    readiness_status: Literal["ok", "degraded"] = "ok"
    return HealthResponse(
        status=readiness_status,
        service=settings.app_name,
        version=settings.app_version,
        request_id=request.state.request_id,
        components={"api": ComponentHealth(status="ok")},
    )
