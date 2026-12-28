# Result Outbox and Shadow Ranking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement approved #79 transactional result pointers, PostgreSQL shadow ranking, and staged revision/staleness reporting without changing visible leaderboard ownership.

**Architecture:** An additive migration records per-context source watermarks, accepted run/index pointers, and separate shadow rows/watermarks. The existing fenced search transactions and direct experiment transaction advance source revisions; a dedicated bounded projector rebuilds shadow ranking using existing ranking rules and exposes a read-only staged endpoint.

**Tech Stack:** Python 3.12, psycopg, FastAPI, Alembic, PostgreSQL, Docker.

**Spec:** `openspec/changes/v2-commit-result-outbox/specs/result-events/spec.md`, `specs/leaderboard/spec.md`, `design.md`.

## Global Constraints

- No Redis/#80, UI cutover, new dependency, or dual visible writer.
- Unique `(run_id, candidate_index)` result identity and `(context, source_revision)` ordering.
- At most 1,000 experiments per context projection pass; oversize reports stale/error and cannot starve other contexts.
- Retain historical experiments, with explicit migration provenance rather than fabricated event times.
- Do not edit GitHub #79 or check unproven task boxes; four coherent commits if feasible.

## Review Focus

- Rolled-back candidate with a reclaimed lease must produce exactly one pointer and revision; Task 1 test.
- Out-of-order staged suffix must not publish an event before ordered acceptance; Task 1 test.
- Historical contexts and direct persisted experiments must be eligible for bounded rebuild; Tasks 2–3 tests.
- Unsupported event versions must not mutate shadow state or stall other contexts; Task 3 test.
- Oversize contexts must report a stable explicit error without starving small contexts; Task 3 test.

---

### Task 1: Atomic accepted-result identities

**Files:** `migrations/versions/0012_result_outbox_shadow.py`, `backend/src/lab/search/orchestration.py`, `backend/src/lab/search/result_events.py`, `backend/tests/integration/test_search_queue.py`, `backend/tests/integration/test_database_foundation.py`.

**Interfaces:** Produces `ResultEventRepository.commit(run_id: UUID, candidate_index: int, experiment_id: UUID, context: tuple[str, str, datetime, datetime]) -> int` called inside the fenced result transaction; PostgreSQL context watermark and pointer event tables.

- [ ] Add integration tests proving serial and indexed accepted results have unique pointer/revision, rollback leaves no phantom, and duplicate old worker/failed/discarded outcome leaves counts unchanged.
- [ ] Run focused integration tests; expect missing tables or pointers.
- [ ] Add migration and call result-event repository at the accepted result transaction boundary; keep current visible refresh unchanged.
- [ ] Rerun focused tests; expect PASS; commit `feat(result-events): commit accepted result pointers (#79)`.

### Task 2: Versioned pointers and direct revision readback

**Files:** `backend/src/lab/search/result_events.py`, `backend/src/lab/api.py`, `backend/tests/unit/test_result_events.py`, `backend/tests/integration/test_experiment_storage.py`.

**Interfaces:** Consumes Task 1 context watermark. Produces `advance_context(connection, context) -> int` for direct persisted experiments and `source_revision_for(connection, context) -> int`; event reader rejects unknown versions.

- [ ] Add failing unit/integration tests for pointer-only content, unsupported version, and direct experiment revision advancement with no pointer.
- [ ] Run tests; expect fail.
- [ ] Implement version validation and wrap direct experiment, revision, and legacy refresh in one transaction.
- [ ] Rerun focused tests; expect PASS; commit `feat(result-events): expose source revisions (#79)`.

### Task 3: Bounded PostgreSQL shadow projection

**Files:** `backend/src/lab/leaderboard/shadow.py`, `backend/src/lab/leaderboard/shadow_worker.py`, `docker-compose.yml`, `backend/tests/integration/test_leaderboard.py`.

**Interfaces:** Consumes context watermark and versioned pointers. Produces `ShadowProjector.project_once() -> bool`, a separate process entrypoint, shadow rows and projected revision.

- [ ] Add failing integration tests for null eligibility, ties, old/new contexts, unsupported event, oversize fairness and restart/rebuild parity.
- [ ] Run focused tests; expect fail.
- [ ] Implement one context per transaction with `FOR UPDATE SKIP LOCKED`, a 1,001-row limit probe, durable error state, and unchanged visible rank writes; add independent Compose service.
- [ ] Rerun focused tests; expect PASS; commit `feat(leaderboard): project bounded shadow ranks (#79)`.

### Task 4: Staged comparison endpoint and evidence

**Files:** `backend/src/lab/api.py`, `backend/src/lab/leaderboard/shadow.py`, `backend/tests/integration/test_leaderboard.py`, `docs/architecture/refinement-verification.md`.

**Interfaces:** Consumes shadow rows and source/projected revisions. Produces `GET /api/leaderboard/shadow` with source_revision, projected_revision, stale, error, and independently ranked rows; legacy endpoint remains unchanged.

- [ ] Add failing HTTP/integration tests for stale-before-project, projection failure and rebuild, read isolation, and 1,000-trial ceiling.
- [ ] Run focused tests; expect fail.
- [ ] Implement staged read, record honest measurement/comparison and rollback evidence; remove temporary probes.
- [ ] Run focused and full local gates; expect PASS or report failures; commit `feat(leaderboard): expose staged shadow comparison (#79)`.

## Release Gate

Self-review full branch, run `make spec lint typecheck unit integration docs build web` in Ubuntu/Docker, record actual results and measurements, push and open a scoped PR once authorized, and await seven exact-head Analyze Code jobs. Only mark tasks fully evidenced by their named passing jobs; leave GitHub #79 unchanged.
