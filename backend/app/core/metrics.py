from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS = Counter(
    "enterprisemind_http_requests_total",
    "HTTP requests processed by route and status.",
    ("method", "route", "status"),
)
HTTP_DURATION = Histogram(
    "enterprisemind_http_request_duration_seconds",
    "HTTP request duration by route.",
    ("method", "route"),
)
HTTP_IN_PROGRESS = Gauge(
    "enterprisemind_http_requests_in_progress",
    "HTTP requests currently being processed.",
)
MODEL_CALLS = Counter(
    "enterprisemind_model_calls_total",
    "Language-model calls by provider, model, and status.",
    ("provider", "model", "status"),
)
TOOL_CALLS = Counter(
    "enterprisemind_tool_calls_total",
    "Tool calls by tool and status.",
    ("tool", "status"),
)
WORKFLOW_RUNS = Counter(
    "enterprisemind_workflow_runs_total",
    "Agent workflow runs by workflow type and status.",
    ("workflow_type", "status"),
)


def prometheus_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
