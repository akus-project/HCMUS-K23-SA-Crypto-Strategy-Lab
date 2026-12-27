# Issue #13 Operations Readiness Implementation Plan

> **For agentic workers:** Execute this plan inline with Superpowers TDD and verify every task before recording completion.

**Goal:** Improve observable health, structured operational logs, and repeatable local operations without provisioning cloud infrastructure or implementing business capabilities.

**Architecture:** Reuse FastAPI health/readiness routes, the separate worker process, Docker Compose health checks, and Make targets. Add standard-library JSON logging with request/job/experiment context. Keep queue-specific metrics behind their owning queue implementation; no queue, job table, or job handlers exist on `main`.

**Tech Stack:** Python 3.12, FastAPI, PostgreSQL, Docker Compose, Python standard library, existing Make/CI validation.

**Spec:** `openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md` decision 12 and task 3.15; Issue #13.

## Global Constraints

- Preserve the Python two-role topology and PostgreSQL as the selected durable queue.
- Do not provision Azure or add a broker, service split, database table, or UI change.
- Do not emit fabricated queue/job metrics before an actual durable queue exists.
- Use existing local commands and seven CI jobs; keep task 3.15 unchecked until the queue metrics dependency is implemented and verified.
- Do not add a runtime dependency unless the selected implementation requires it.

## Review Focus

- Missing or invalid incoming request IDs must not break requests or allow header injection.
- API liveness must remain available when PostgreSQL is unavailable; readiness must fail closed.
- JSON logs must serialize exceptions and Unicode safely, without recording query strings or request bodies.
- Request/job/experiment IDs must stay isolated across concurrent async requests and worker tasks.
- Shutdown and rollback instructions must preserve the named local database volume.

---

## Approaches

1. Add a metrics dependency and expose queue gauges immediately. Rejected because the durable queue and job handlers are not implemented; a zero-valued metric would falsely imply measured queue state.
2. Reuse existing health checks, add standard-library structured logging/context propagation, document the operational commands, and leave queue-specific metrics gated on the real queue. Chosen for truthful evidence, no extra runtime dependency, and clear ownership boundaries.

## Tasks

### Task 1: Structured logs and correlation

- Add failing tests for JSON log fields, async context isolation, valid/invalid request IDs, and response correlation headers.
- Implement a JSON formatter and scoped request/job/experiment context with the standard library.
- Configure API and worker logging and emit one request completion record without query/body data.
- Run the focused tests, then unit/lint/type gates.

### Task 2: Health and Compose readiness

- Add a failing API test proving liveness remains 200 while PostgreSQL is unavailable and readiness returns 503.
- Point the Compose API health check at `/readyz`; retain `/healthz` as process liveness and the worker database probe as its readiness check.
- Verify a Compose startup, service health, database connection, and a stop/start that preserves its named volume.

### Task 3: Local operations runbook and traceability

- Document setup, startup, health/readiness, request log correlation, service inspection, clean shutdown, code rollback, and the limits of database migration rollback.
- Update the observability/development views and OpenSpec implementation notes.
- Keep task 3.15 unchecked and Issue #13 open while queue metrics require the unimplemented job queue from related capability work.
- Run `make validate`, inspect the full diff, update the Issue #13 progress note, and prepare a non-draft PR with exact Actions evidence.
