"""Tests for operational log structure and request correlation."""

from __future__ import annotations

import asyncio
import json
import logging
import sys

import httpx
import pytest

from lab.api import app
from lab.observability import JsonLogFormatter, correlation_context, redact_secrets


def test_json_log_formatter_includes_context_fields() -> None:
    record = logging.LogRecord("lab.test", logging.INFO, __file__, 1, "hello", (), None)

    with correlation_context(request_id="req-123", job_id="job-4", experiment_id="exp-2"):
        rendered = JsonLogFormatter().format(record)

    data = json.loads(rendered)
    assert data["timestamp"]
    assert data["level"] == "INFO"
    assert data["logger"] == "lab.test"
    assert data["message"] == "hello"
    assert data["request_id"] == "req-123"
    assert data["job_id"] == "job-4"
    assert data["experiment_id"] == "exp-2"


def test_json_log_formatter_preserves_approved_worker_fields_only() -> None:
    record = logging.LogRecord("lab.worker", logging.INFO, __file__, 1, "job_started", (), None)
    record.worker_id = "worker-7"
    record.job_class = "search_step"
    record.run_id = "run-3"
    record.dsn = "postgresql://secret:password@db/private"
    record.payload = {"credential": "must-not-appear"}
    record.unapproved = "must-not-appear"

    data = json.loads(JsonLogFormatter().format(record))

    assert data["worker_id"] == "worker-7"
    assert data["job_class"] == "search_step"
    assert data["run_id"] == "run-3"
    assert "dsn" not in data
    assert "payload" not in data
    assert "unapproved" not in data


@pytest.mark.asyncio
async def test_correlation_context_is_isolated_between_async_tasks() -> None:
    async def current_request(request_id: str) -> str | None:
        with correlation_context(request_id=request_id):
            await asyncio.sleep(0)
            record = logging.LogRecord("lab.test", logging.INFO, __file__, 1, "hello", (), None)
            return json.loads(JsonLogFormatter().format(record))["request_id"]

    assert await asyncio.gather(current_request("first"), current_request("second")) == [
        "first",
        "second",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("request_id", ["provided-123", "bad value\r\nInjected: yes", "x" * 200])
async def test_request_id_is_echoed_safely_and_logged(
    request_id: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    transport = httpx.ASGITransport(app=app)
    with caplog.at_level(logging.INFO, logger="lab.api.request"):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/healthz?secret=do-not-log", headers={"X-Request-ID": request_id}
            )

    response_id = response.headers["x-request-id"]
    assert response.status_code == 200
    if request_id == "provided-123":
        assert response_id == request_id
    else:
        assert response_id != request_id
    event = next(record for record in caplog.records if record.name == "lab.api.request")
    assert event.request_id == response_id
    assert event.path == "/healthz"
    assert "secret" not in event.getMessage()


@pytest.mark.asyncio
async def test_rejected_authentication_log_omits_bearer_and_ticket_query(
    caplog: pytest.LogCaptureFixture,
) -> None:
    bearer = "synthetic-secret-access-token"
    ticket = "synthetic-secret-ws-ticket"
    transport = httpx.ASGITransport(app=app)
    with caplog.at_level(logging.INFO, logger="lab.api.request"):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/experiments?ticket={ticket}",
                headers={"Authorization": f"Bearer {bearer}"},
            )

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid access token"}
    events = [
        json.loads(JsonLogFormatter().format(record))
        for record in caplog.records
        if record.name == "lab.api.request"
    ]
    assert events
    rendered = json.dumps(events)
    assert bearer not in rendered
    assert ticket not in rendered
    assert events[-1]["status_code"] == 401
    assert events[-1]["path"] in {"/api/experiments", "unmatched"}


def test_json_log_formatter_redacts_authorization_ticket_and_credentials() -> None:
    message = (
        "Authorization: Bearer bearer-secret "
        "ticket=query-ticket password=password-secret "
        "postgresql://lab_api:url-password@db.internal/lab"
    )
    assert "bearer-secret" not in redact_secrets(message)
    assert "query-ticket" not in redact_secrets(message)
    assert "password-secret" not in redact_secrets(message)
    assert "url-password" not in redact_secrets(message)
    assert "[REDACTED]" in redact_secrets(message)

    record = logging.LogRecord("lab.test", logging.INFO, __file__, 1, message, (), None)
    record.failure_category = "Bearer extra-secret"
    record.failure_categories = ["ticket=list-secret", "model_timeout"]
    try:
        try:
            raise ValueError("credential=exception-secret ticket=exception-ticket")
        except ValueError:
            record.exc_info = sys.exc_info()
            rendered = JsonLogFormatter().format(record)
    finally:
        record.exc_info = None

    data = json.loads(rendered)
    rendered_text = json.dumps(data)
    for secret in (
        "bearer-secret",
        "query-ticket",
        "password-secret",
        "url-password",
        "extra-secret",
        "list-secret",
        "exception-secret",
        "exception-ticket",
    ):
        assert secret not in rendered_text
    assert data["failure_categories"][1] == "model_timeout"


@pytest.mark.asyncio
async def test_liveness_remains_available_when_database_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://invalid:invalid@127.0.0.1:1/invalid")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        live = await client.get("/healthz")
        ready = await client.get("/readyz")

    assert live.status_code == 200
    assert ready.status_code == 503
