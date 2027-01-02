"""Structured operational logging and correlation context."""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

_REDACTED = "[REDACTED]"
_URL_PASSWORD_PATTERN = re.compile(
    r"(?i)\b([a-z][a-z0-9+.-]*://[^:/\s@]+:)([^@\s/]+)(@)"
)
_AUTHORIZATION_PATTERN = re.compile(
    r"(?i)\b(authorization\s*[:=]\s*)(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]+"
)
_BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_QUERY_SECRET_PATTERN = re.compile(
    r"(?i)([?&](?:ticket|token|access_token|refresh_token|id_token|code|api_key)=)[^&\s\"'<>]+"
)
_KEY_VALUE_SECRET_PATTERN = re.compile(
    r"(?i)(?P<key>[\"']?\b(?:password|passwd|secret|token|access_token|refresh_token|"
    r"id_token|ticket|credential|credentials|api_key|authorization)\b[\"']?\s*[:=]\s*)"
    r"(?P<value>\"[^\"]*\"|'[^']*'|[^\s,;&}]+)"
)


def redact_secrets(text: str) -> str:
    """Remove credential-bearing fields from free-form text before logging."""
    value = _URL_PASSWORD_PATTERN.sub(rf"\1{_REDACTED}\3", text)
    value = _AUTHORIZATION_PATTERN.sub(rf"\1{_REDACTED}", value)
    value = _BEARER_PATTERN.sub(f"Bearer {_REDACTED}", value)
    value = _QUERY_SECRET_PATTERN.sub(rf"\1{_REDACTED}", value)
    return _KEY_VALUE_SECRET_PATTERN.sub(
        lambda match: f"{match.group('key')}{_REDACTED}", value
    )


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _redact_value(item) for key, item in value.items()}
    return value

request_id_context: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)
job_id_context: contextvars.ContextVar[str | None] = contextvars.ContextVar("job_id", default=None)
experiment_id_context: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "experiment_id", default=None
)


@contextmanager
def correlation_context(
    *, request_id: str | None = None, job_id: str | None = None, experiment_id: str | None = None
) -> Iterator[None]:
    """Set correlation identifiers for the current synchronous or async context."""
    variables = (
        (request_id_context, request_id),
        (job_id_context, job_id),
        (experiment_id_context, experiment_id),
    )
    tokens = [(variable, variable.set(value)) for variable, value in variables]
    try:
        yield
    finally:
        for variable, token in reversed(tokens):
            variable.reset(token)


class JsonLogFormatter(logging.Formatter):
    """Render log records as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        event: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
            "request_id": getattr(record, "request_id", request_id_context.get()),
            "job_id": getattr(record, "job_id", job_id_context.get()),
            "experiment_id": getattr(record, "experiment_id", experiment_id_context.get()),
        }
        for key in (
            "method",
            "path",
            "status_code",
            "duration_ms",
            "worker_id",
            "job_class",
            "run_id",
            "model_version",
            "score_mapping_version",
            "enqueued",
            "attempted",
            "classified",
            "duplicates",
            "failed",
            "lease_lost",
            "failure_categories",
            "failure_category",
            "backlog",
        ):
            if hasattr(record, key):
                event[key] = _redact_value(getattr(record, key))
        if record.exc_info:
            event["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(event, ensure_ascii=False, separators=(",", ":"))


def configure_logging() -> None:
    """Configure a JSON stream handler once for the process root logger."""
    root = logging.getLogger()
    if not any(getattr(handler, "_lab_json_handler", False) for handler in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonLogFormatter())
        handler._lab_json_handler = True  # type: ignore[attr-defined]
        root.addHandler(handler)
    root.setLevel(logging.INFO)
