from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_trace_id: ContextVar[str | None] = ContextVar("trace_id", default=None)


def current_request_id() -> str | None:
    return _request_id.get()


def current_trace_id() -> str | None:
    return _trace_id.get()


@contextmanager
def observability_context(
    *,
    request_id: str | None = None,
    trace_id: str | None = None,
) -> Iterator[None]:
    request_token = _request_id.set(request_id or _request_id.get())
    trace_token = _trace_id.set(trace_id or _trace_id.get())
    try:
        yield
    finally:
        _trace_id.reset(trace_token)
        _request_id.reset(request_token)
