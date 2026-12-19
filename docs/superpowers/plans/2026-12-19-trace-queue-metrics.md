# Trace Queue Metrics Implementation Plan

**Goal:** Report measured trace queue activity instead of misleading zero values at `/metrics`.

**Approved design:** The user approved the mapping in this conversation on 2026-12-19.
Reuse `PostgresJobQueue.metrics`, `QueueMetrics`, and `render_queue_metrics`; read both queue
tables in the existing repeatable-read transaction. Do not generalize search job ownership.
Separate trace metrics or a history table were rejected because the existing fixed-label
contract can represent the current persisted trace rows without a new API or migration.

**Spec:** `openspec/changes/bootstrap-crypto-strategy-lab/specs/operations/spec.md`.
**Tech stack:** Python 3.12, psycopg, PostgreSQL, pytest, Docker Compose.

## Constraints and review focus

- Keep metric names, fixed labels, histogram buckets, and database-error HTTP 503 behavior.
- Available and handled unavailable results map to success; failed jobs map to infrastructure
  failure. Trace jobs never count as candidate evaluation failures.
- Delayed retries count as queued but not ready. Age uses original row creation time.
- Durations measure the last recorded execution attempt, not all retry wall time.
- Preflight `trace_limit_exceeded` results have no execution duration, even with stale timestamps.
- Metrics describe retained rows; regeneration can remove terminal observations and reset attempts.
- Preserve the database's single-active-trace constraint in test fixtures.
- No dependencies, migrations, CI changes, or UI changes. Publication was subsequently
  authorized as three commits in one PR, with merge conditional on passing CI.

## Execution

### 1. PostgreSQL regression tests (user action item 3)

- [x] Add `backend/tests/integration/test_queue_metrics.py`, reusing the existing trace experiment
  fixture helper and real PostgreSQL. Cover queued/running/delayed/retried jobs, terminal
  outcomes, missing/stale timestamps, cumulative bucket boundaries, regeneration, mixed queue
  classes, and the rendered endpoint's fixed labels.
- [x] Run the baseline unit suite and existing search telemetry integration regression, then the
  new tests against unchanged production code.
  Confirm regression failures are missing trace measurements, not fixture or service errors.

### 2. Measured snapshot and exposition (user action items 4-5)

- [x] Extend `PostgresJobQueue.metrics(*, now: datetime | None = None) -> QueueMetrics` in
  `backend/src/lab/search/queue.py` to include trace rows in counts, attempts, ready age,
  infrastructure failures, and terminal histograms under `job_class="trace_build"`.
- [x] Preserve existing search semantics and snapshot isolation. Reuse the renderer, changing
  only its search-only help text to describe both queues.
- [x] Rerun focused regression tests and existing search telemetry tests.

### 3. Documentation and verification (user action items 6-7)

- [x] Update the operations delta spec, active design, and local runbook with approved mappings
  and current-row/last-attempt semantics. Keep task 3.15 unchecked.
- [ ] Run `make unit`, `make integration`, `make lint`, `make typecheck`, `make docs`, and
  `make spec` in isolated Ubuntu/Docker; inspect the diff and record results.
- [x] Perform a final review. CI remains pending until separately authorized publication;
  required checks are `CI / integration` and `CI / docs`.

## Verification evidence (2026-12-19)

Ubuntu-24.04 verification uses a source mirror at
`/home/tran-anh-khoa/opencode-work/issue13-trace-metrics-577421a`, Compose project
`csl-issue13-trace-metrics`, and host binding `127.0.0.13`. `make setup` generated
disposable local credentials. Docker's automatic address pools were exhausted; an ignored
verification-only Compose override selects unused internal subnet `10.251.19.0/24`.
Tracked Compose configuration and other stacks remain unchanged.

- Baseline: `make unit` passed 169 tests; the existing PostgreSQL search telemetry test passed.
- RED: the new PostgreSQL suite failed all 18 cases on absent trace measurements.
- GREEN: the 18 new cases plus the existing search telemetry regression passed (19 total).
- Final `make unit`: 169 passed.
- Full integration test directory, using the normal validator with `--no-deps`: 88 passed,
  1 failed, 1 skipped. Failure: `test_web_service_serves_the_offline_dashboard`, because
  the web image did not build and no web service is running. The existing optional Binance
  acceptance test was skipped by its normal opt-in condition; no tests were changed or skipped
  to conceal a failure.
- Backend commands from `make lint`: Ruff passed, 93 files formatted, 2 import contracts kept.
- Backend command from `make typecheck`: mypy passed all 57 source files.
- `make docs`: passed, validating links in 84 Markdown files.
- `make spec`: passed.
- Independent read-only review: no Critical, Important, or Minor findings.
- `docker compose build api worker migrate validator`: passed.
- Recreated API reached healthy state. In-container HTTP requests to the rebuilt Uvicorn API
  returned 200 for `/healthz`, `/readyz`, and `/metrics`; the trace state counts matched a direct
  PostgreSQL query (one succeeded trace, one recorded attempt, and a populated success histogram).
  The verification-only internal network did not expose the host loopback port, so this smoke
  used `docker compose exec -T api python -` with `urllib.request.urlopen` against
  `http://127.0.0.1:8000`, not the ASGI test transport.
- Post-rebuild focused verification: 19 passed; final `make docs` passed. `make down`
  removed only the isolated test project's containers/network and preserved its seeded volume.

**Known baseline gates:** Unchanged `make setup` failed in the frontend build:
`App.test.tsx` timed out in “opens News through the workspace command and preserves independent
chart selections” and “navigates from an actual stored trade and clears only the matching chart
selection”; `ChartPanel.trace.test.tsx` failed “places stored execution markers on verified
historical candles without live history” (77 passed, 3 failed). The user explicitly approved
continuing isolated backend verification without repairing or weakening frontend checks.
The full `make lint`/`make typecheck` targets also build that frontend, so only their backend
commands are reported as passing. A bare combined `pytest` additionally encountered pre-existing
duplicate module names for unit/integration leaderboard, news collection, and news sentiment
tests; both directories were then run separately as the Makefile does.

**Closure:** Required publication checks are `CI / integration` and `CI / docs`; record the
new run URL and results in the PR. Local evidence above does not replace those checks.
Task 3.15 and issue #13 remain incomplete because this patch fixes trace telemetry only.
