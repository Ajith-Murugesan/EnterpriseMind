import logging
import re
from time import perf_counter
from uuid import uuid4

from opentelemetry import trace
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.context import observability_context
from app.core.metrics import HTTP_DURATION, HTTP_IN_PROGRESS, HTTP_REQUESTS

logger = logging.getLogger(__name__)
CONTEXT_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _context_id(value: str | None) -> str:
    if value and CONTEXT_ID_PATTERN.fullmatch(value):
        return value
    return str(uuid4())


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        request_id = _context_id(request.headers.get("X-Request-ID"))
        trace_id = _context_id(request.headers.get("X-Trace-ID"))
        request.state.request_id = request_id
        request.state.trace_id = trace_id
        started = perf_counter()
        status_code = 500
        HTTP_IN_PROGRESS.inc()
        with observability_context(request_id=request_id, trace_id=trace_id):
            span = trace.get_current_span()
            if span.is_recording():
                span.set_attribute("enterprisemind.request_id", request_id)
                span.set_attribute("enterprisemind.trace_id", trace_id)
            try:
                response = await call_next(request)
                status_code = response.status_code
            except Exception:
                logger.exception(
                    "http_request_failed",
                    extra={"method": request.method, "path": request.url.path},
                )
                raise
            finally:
                route = request.scope.get("route")
                route_path = getattr(route, "path", "unmatched")
                duration = perf_counter() - started
                HTTP_REQUESTS.labels(
                    method=request.method,
                    route=route_path,
                    status=str(status_code),
                ).inc()
                HTTP_DURATION.labels(method=request.method, route=route_path).observe(duration)
                HTTP_IN_PROGRESS.dec()
                logger.info(
                    "http_request_completed",
                    extra={
                        "method": request.method,
                        "route": route_path,
                        "status_code": status_code,
                        "duration_ms": round(duration * 1000, 2),
                    },
                )
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Trace-ID"] = trace_id
            return response
