# Bounded Parallel Search Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement #78 bounded indexed search with fair leased admission, durable ordered acceptance, recovery and serial rollback.

**Architecture:** Keep legacy rows on the existing serial path. New opt-in runs pin a window of 1–4; indexed jobs contain staged terminal results, and a run-locked coordinator commits the contiguous prefix and fences speculative suffixes. Reuse the PostgreSQL queue's dispatch cursor and leases; bound valid candidate leases globally to 1–8 without claiming a physical-process CPU cap.

**Tech Stack:** Python 3.12, FastAPI, psycopg, Alembic, PostgreSQL 18, Docker/Ubuntu.

**Spec:** `openspec/changes/v2-bound-parallel-search/specs/strategy-search/spec.md`, `openspec/changes/v2-bound-parallel-search/design.md`, and the Khoa-approved #78 design packet in this conversation.

## Global Constraints

- No new dependency, broker, UI control, #79 outbox or #63/#64 changes.
- Existing serial runs and unset-window new runs retain their current behavior.
- Do not update remote #78 during its pending merge; leave local checklist items unchecked until named exact-head CI runs pass and trackers can be synchronized.
- Tests must fail before each product change; preserve teammate work and run local checks in an isolated Compose project.

## Review Focus

- A worker finishing after its lease expires must not stage or accept a result.
- Pause with a queued retry must not admit new work or expend paused active time.
- A large staged result must not create an experiment before ordered acceptance.
- Concurrent dispatch must preserve both run fairness and existing job-class rotation.
- Duration cutoff with a gap must discard the suffix while preserving only its committed prefix.

---

### Task 1: Indexed reservation and admission (1.1)

**Files:** `migrations/versions/0011_bounded_parallel_search.py` (new), `backend/src/lab/config.py`, `backend/src/lab/api.py`, `backend/src/lab/search/queue.py`, `backend/src/lab/search/orchestration.py`; integration tests in `backend/tests/integration/test_search_queue.py`, unit tests in `backend/tests/unit/test_search_orchestration.py`.

**Interfaces:** New runs pin nullable `parallel_window` and `next_reserved_index`; null means legacy. Use existing `next_candidate_index` as next *accepted* index. A global dispatch-row lock and last-run cursor serialize valid-lease admission, without counting queued reservations as active evaluations.

- [ ] Add real two-run PostgreSQL admission and class/run-rotation tests and config boundary tests; run them and observe the intended failure.
- [ ] Implement the smallest additive schema, opt-in env validation, new-run pinning and W/G reservations/claims; run focused tests to green.
- [ ] Run both search unit and integration tests; commit the coherent reservation slice.

### Task 2: Durable staging and ordered acceptance (1.2)

**Files:** `backend/src/lab/search/queue.py`, `backend/src/lab/search/orchestration.py`, `backend/tests/integration/test_search_queue.py`, `backend/tests/unit/test_search_orchestration.py`.

**Interfaces:** Stage terminal metrics and trades or candidate failure only on a valid fenced job; advance `next_candidate_index` through contiguous staged indices under a run lock. Existing experiment/trade/leaderboard transaction remains the only accepted-result writer.

- [ ] Add shuffled-result/tie/failure/crash/retry tests; verify RED on real PostgreSQL and unit code.
- [ ] Implement stage/accept/refill with accepted-only effects; verify focused and existing search tests GREEN.
- [ ] Commit the ordered acceptance slice.

### Task 3: Stops, deadline and counters (2.1)

**Files:** `backend/src/lab/search/queue.py`, `backend/src/lab/search/orchestration.py`, `backend/src/lab/api.py`, `backend/tests/integration/test_search_api.py`, `backend/tests/integration/test_search_queue.py`.

**Interfaces:** Persist first excluded index and observed duration cutoff; discarded jobs may not emit an experiment or rank. Expose reserved/evaluated/accepted/discarded/failed alongside unchanged legacy fields.

- [ ] Add stop-at-index and deadline-gap tests including no speculative experiment/rank and truthful counters; verify RED.
- [ ] Implement fence/counters, test GREEN, and commit this slice.

### Task 4: Pause, fencing and bounded worker execution (2.2)

**Files:** `backend/src/lab/search/queue.py`, `backend/src/lab/search/orchestration.py`, `backend/src/lab/worker.py`, `backend/tests/integration/test_search_queue.py`, `backend/tests/unit/test_search_orchestration.py`.

**Interfaces:** Run and lease generations reject old owners; pause drains or fences remaining indices without refill. Per-worker execution owns at most one process-pool evaluation and records late/stale computation without asserting strict global CPU bounds.

- [ ] Add pause/retry/expiry/restart/hash/active-time tests and worker-limit fixtures; verify RED.
- [ ] Implement generation fencing and bounded worker behavior; test GREEN and commit.

### Task 5: Parity, rollback and evidence (2.3)

**Files:** focused tests above and `docs/architecture/refinement-verification.md` only if required to record new #78 evidence; remove code made dead by the new path, without removing legacy compatibility.

**Interfaces:** New indexed W=1/W=4 match on frozen input and tied ranking; unset env retains serial behavior. Migration upgrade is verified from existing schema.

- [ ] Add frozen-input two-run parity and serial opt-out/restart/migration tests; verify RED.
- [ ] Implement only what these reveal; run focused tests GREEN, collect raw measured throughput, resources and discards, and state the limits.
- [ ] Run `make spec`, `lint`, `typecheck`, `security`, `unit`, `integration`, `build`, `web`, `docs` sequentially in isolated Ubuntu/Docker, fixing genuine failures test-first; commit the final coherent slice.
- [ ] Self-review the complete diff; open one scoped PR, run all seven exact-head `Analyze Code` jobs, and report SHA, URLs and task-to-evidence mapping. Do not edit remote #78 or archive/close it.
