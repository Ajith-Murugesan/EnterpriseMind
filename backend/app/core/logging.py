import json
import logging
import re
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.context import current_request_id, current_trace_id

REDACTION_PATTERNS = (
    re.compile(r"gsk_[A-Za-z0-9]+"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+=*"),
    re.compile(r"(?i)(api[_ -]?key|password|secret|token)([\"'=:\s]+)[^\s,;}]+"),
)
SAFE_LOG_FIELDS = (
    "method",
    "route",
    "status_code",
    "duration_ms",
    "provider",
    "model",
    "tool",
    "workflow_type",
    "error_code",
)


def redact_log_value(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]"
            if any(term in key.casefold() for term in ("password", "secret", "token", "api_key"))
            else redact_log_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_log_value(item) for item in value]
    if not isinstance(value, str):
        return value
    redacted = value
    for pattern in REDACTION_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": redact_log_value(record.getMessage()),
            "request_id": current_request_id(),
            "trace_id": current_trace_id(),
        }
        if record.exc_info:
            payload["exception"] = redact_log_value(self.formatException(record.exc_info))
        for field in SAFE_LOG_FIELDS:
            if hasattr(record, field):
                payload[field] = redact_log_value(getattr(record, field))
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_logging() -> None:
    settings = get_settings()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level)
