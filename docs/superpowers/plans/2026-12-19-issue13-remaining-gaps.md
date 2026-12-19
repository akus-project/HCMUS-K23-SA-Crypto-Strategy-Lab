# Issue #13 Remaining Gaps Implementation Plan

> **For agentic workers:** Implement one task at a time in this session. Do not commit, push, open a PR, or merge without explicit authorization.

**Goal:** Complete and document the approved local operational work for issue #13 without marking task 3.15 complete before required Actions and acceptance evidence pass.

**Architecture:** Preserve the API/worker/PostgreSQL topology and the current worker health socket. Extend the existing trace child result pipe with phase reports, cancel an in-flight queue claim on shutdown, and keep operational changes within the existing JSON logger, measured queue exposition, and disposable Compose test environment.

**Tech Stack:** Python 3.12, asyncio, multiprocessing pipe, PostgreSQL, pytest, Docker Compose, Markdown/OpenSpec.

**Spec:** `openspec/changes/bootstrap-crypto-strategy-lab/design.md`, sections 12 and “Issue #13 follow-up decisions”; `openspec/changes/bootstrap-crypto-strategy-lab/specs/operations/spec.md`; `docs/operations/issue-13-tracker.md`.

## Global Constraints

- Worker readiness and liveness use the worker-owned Unix socket, 2-second probe timeout, and 20-second database freshness/stall limits.
- Keep the worker socket private, reject another live owner, and recover a socket left by a dead owner.
- Preserve trace deadlines, lease fencing, retries, and candidate draining.
- On shutdown, cancel an in-flight `claim_next`; a claim already committed before cancellation takes effect follows existing drain/fencing behavior.
- Log only approved fixed fields; never serialize secrets, DSNs, arbitrary extras, or job payloads.
- Do not package sentiment inference until a production classification path is approved.
- Do not add non-queue telemetry, monitoring dependencies, shared metric storage, or a worker metrics endpoint.
- Run destructive rollback tests only against a unique disposable Compose project/database; never downgrade or delete the existing named volume.
- Keep task 3.15 unchecked until its named Actions checks and acceptance criteria pass.

## Review Focus

- Trace child is blocked on PostgreSQL while CPU replay can legitimately exceed 20 seconds: assert distinct phases and readiness behavior.
- Shutdown races a blocked `claim_next`: assert its transaction rolls back and no newly claimed job starts after shutdown.
- A crash leaves the socket inode behind: assert restart succeeds without replacing a live owner's socket.
- Log extras contain an unapproved key or a DSN: assert the serialized event omits both.
- Rollback restore is incomplete or performed against the existing volume: constrain commands and assertions to a uniquely named disposable project.

---

### Task 1: Report trace-child work phases to worker readiness

**Files:**
- Modify: `backend/src/lab/trace/worker.py`
- Modify: `backend/src/lab/backtest/trace.py`
- Modify: `backend/src/lab/worker.py`
- Modify: `backend/src/lab/worker_health.py` only if the existing state API needs a typed phase setter
- Test: `backend/tests/unit/test_worker_health.py`
- Test: `backend/tests/integration/test_worker_process_health.py`

**Interfaces:**
- Reuse the existing multiprocessing result pipe and worker-owned `WorkerHealth`.
- Child phase reports are bounded fixed values (`database` or `compute`); final result and trace deadline protocol remain intact.
- Parent applies phase changes on its event loop; child reports database work around connect/read/stage and compute during replay/serialization.
- `trace_experiment` accepts an optional phase callback so strategy-definition reads remain distinguishable from synchronous replay.

- [x] Write a regression that demonstrates parent health remains in database phase while child database work is blocked, and enters compute during replay.
- [x] Run the focused regression and confirm it fails before implementation.
- [x] Add bounded phase messages to the existing pipe protocol and update parent health state without changing lease supervision or the 60-second trace deadline.
- [ ] Run focused trace and worker-health tests; run the real PostgreSQL blocked-database case and confirm readiness fails after the existing 20-second limit while liveness remains responsive.

### Task 2: Cancel an in-flight queue claim during shutdown

**Files:**
- Modify: `backend/src/lab/worker.py`
- Test: `backend/tests/integration/test_worker_process_health.py`
- Update: `openspec/changes/bootstrap-crypto-strategy-lab/specs/operations/spec.md` if the cancellation boundary needs observable wording

**Interfaces:**
- Reuse the existing `stop` event and `PostgresJobQueue.claim_next`.
- Do not add a queue release API or change committed-claim drain/fencing behavior.

- [x] Add a PostgreSQL regression that blocks a queue claim, sends SIGTERM, and asserts the claim transaction is cancelled/rolled back and no job starts after the claim returns.
- [x] Run the test against the current worker and record the failure.
- [x] Race the claim task against shutdown; cancel and await the claim task on shutdown, preserving transaction rollback. If claim commit wins the race, preserve existing handling for that already-claimed job.
- [ ] Run the shutdown regression and existing candidate-drain, trace termination, and worker process tests.

### Task 3: Complete the approved structured logging contract

**Files:**
- Modify: `backend/src/lab/observability.py`
- Modify: `backend/src/lab/worker.py`
- Modify: `backend/src/lab/trace/worker.py`
- Modify: `backend/src/lab/search/orchestration.py`
- Test: `backend/tests/unit/test_observability.py`
- Test: `backend/tests/integration/test_worker_process_health.py` or the existing trace-worker integration test

**Interfaces:**
- Keep current `JsonLogFormatter` fields and correlation-context usage.
- Add fixed allowlisted `worker_id`, `job_class`, and `run_id` fields where available; trace logs use job/experiment IDs and omit run ID.
- Configure JSON logging in the trace child process; never serialize arbitrary `LogRecord` extras.

- [x] Add failing formatter tests for approved field preservation and rejection of arbitrary extras/DSNs.
- [x] Add a real trace-child failure test that observes one JSON event with job/experiment correlation and no payload or credentials.
- [x] Implement the fixed field allowlist and pass context explicitly across process boundaries.
- [ ] Run observability, worker, and trace logging tests.

### Task 4: Reconcile telemetry and sentiment packaging deferrals

**Files:**
- Update: `openspec/changes/bootstrap-crypto-strategy-lab/design.md`
- Update: `openspec/changes/bootstrap-crypto-strategy-lab/specs/operations/spec.md`
- Update: `docs/operations/issue-13-tracker.md`
- Update: `docs/operations/local-runbook.md`
- Do not modify: dependency manifests or lockfiles

**Interfaces:**
- Queue/job metrics remain the only approved operational exposition in this scope.
- Sentiment inference packaging remains deferred because no production source invokes the analyzer/service.
- Keep task 3.15 unchecked while deferred acceptance remains incomplete.

- [x] Add/reconcile observable requirements and scenario wording so deferrals are explicit and do not claim the unimplemented signals or inference are available.
- [x] Record that candle/reconnect/gap, experiment-duration, news/sentiment, and WebSocket-client metrics are deferred pending a separately approved ownership/exposition design.
- [x] Record that inference packaging awaits an approved production caller, model license, pinned runtime, and artifact/footprint proposal.
- [ ] Run OpenSpec validation and documentation-link validation.

### Task 5: Rehearse code/schema rollback in disposable storage

**Files:**
- Update: `docs/operations/local-runbook.md`
- Test evidence: disposable Compose project and local test database only

**Interfaces:**
- Current schema head is `0010_news_sentiment`; rollback may remove persisted queue and sentiment state.
- The existing named volume is prohibited as a rehearsal target.

- [x] Create a unique Compose project and disposable database; verify its project/database identity before any destructive command.
- [x] Seed queue and sentiment records, take a PostgreSQL backup, and verify the backup can be read.
- [x] Rehearse the approved code/schema rollback and restore, then verify migration head, seeded records, worker/API readiness, and `/metrics`.
- [x] Remove only the disposable project and its volume; verify the existing project and named volume remain untouched.
- [x] Record exact commands, results, and the non-production boundary in the runbook.

### Task 6: Reconcile trackers and run final gates

**Files:**
- Update: `docs/operations/issue-13-tracker.md`
- Update: `openspec/changes/bootstrap-crypto-strategy-lab/tasks.md` only when canonical task acceptance is actually verified
- Update: GitHub issues #1 and #13 only with matching verified progress; preserve unrelated content

- [ ] Reconcile worker behavior, logging, deferrals, rollback evidence, and current README/development/deployment statements against code and tests.
- [ ] Run `make spec`, `make lint`, `make typecheck`, `make unit`, `make integration`, `make build`, `make web`, and `make docs` in Ubuntu/Docker as applicable; record every result and failure without weakening tests.
- [ ] Obtain independent review of the final diff and resolve findings.
- [ ] Leave task 3.15 unchecked until `CI / integration` and `CI / docs` pass and the remaining human deployment acceptance is satisfied; re-read tasks.md and issues #1/#13.

## Self-Review

- Spec coverage: worker responsiveness and shutdown are Tasks 1–2; logging is Task 3; telemetry and inference deferrals are Task 4; rollback evidence is Task 5; documentation, trackers, and verification are Task 6.
- Failure paths: dead socket ownership is already covered by a RED→GREEN unit test and real crash/restart test; new trace, shutdown, logging, and restore regressions are assigned to their owning tasks.
- Scope: no UI, dependency, migration, monitoring stack, production deployment, commit, or publication work is included.
- Tracker state: canonical task 3.15 remains unchecked; no checklist completion is inferred from this plan.
