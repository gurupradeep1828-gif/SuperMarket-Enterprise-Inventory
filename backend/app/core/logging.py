"""Structured logging with automatic redaction of sensitive fields."""

import json
import logging
import sys
from typing import Any

SENSITIVE_KEYS = frozenset({
    "password",
    "password_hash",
    "new_password",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "secret",
    "webhook_secret",
    "api_key",
    "credentials",
    "encrypted_credentials_reference",
})


def redact_dict(data: Any) -> Any:
    """Recursively mask sensitive dictionary keys before logging or auditing."""
    if isinstance(data, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in SENSITIVE_KEYS else redact_dict(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_dict(item) for item in data]
    return data


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON for CloudWatch / container stdout."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, datefmt="%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = record.request_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(*, debug: bool = False) -> None:
    """Configure root logger for structured JSON output."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if debug else logging.INFO)
