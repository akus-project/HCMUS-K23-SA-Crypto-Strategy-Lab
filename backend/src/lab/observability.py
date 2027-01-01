"""Structured operational logging and correlation context."""

from __future__ import annotations

import contextvars
import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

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
            "message": record.getMessage(),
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
                event[key] = getattr(record, key)
        if record.exc_info:
            event["exception"] = self.formatException(record.exc_info)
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
