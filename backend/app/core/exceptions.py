from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.errors import AppError


def _problem(
    request: Request,
    *,
    status_code: int,
    code: str,
    title: str,
    detail: str,
    errors: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "code": code,
        "title": title,
        "detail": detail,
        "request_id": request.state.request_id,
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(status_code=status_code, content=body)


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return _problem(
        request,
        status_code=422,
        code="validation_error",
        title="Request validation failed",
        detail="One or more request fields are invalid.",
        errors=[
            {
                "location": [str(part) for part in error["loc"]],
                "message": error["msg"],
                "type": error["type"],
            }
            for error in exc.errors()
        ],
    )


async def app_exception_handler(request: Request, exc: AppError) -> JSONResponse:
    return _problem(
        request,
        status_code=exc.status_code,
        code=exc.code,
        title=exc.title,
        detail=exc.detail,
    )


def register_exception_handlers(application: FastAPI) -> None:
    application.add_exception_handler(AppError, app_exception_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)
