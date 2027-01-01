# Research Ownership Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep accepted research private to its server-derived owner and quarantine historical research until separately authorized attribution.

**Architecture:** Add owner lineage to existing PostgreSQL roots and pointer rows, inherit child access through parent joins, and enforce authorization in repository queries. Backfill legacy ancestry without rewriting provenance. Use an offline operator-only transaction for audited attribution, never a researcher claim endpoint. Fail closed on global rank/shadow reads for OIDC researchers pending #102.

**Tech Stack:** Python 3.12, FastAPI, psycopg, Alembic, PostgreSQL, pytest, Ubuntu/Docker.

**Spec:** `openspec/changes/v28-scope-research-ownership/specs/research-ownership/spec.md`; approved boundary and exclusions in [issue #100](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/100#issuecomment-8180954902).

## Global Constraints

- Synthetic-only OIDC, loopback-only trusted demo; no real IdP, live migration, public ingress, new spend, or teammate-scope work.
- Keep shared candles and provider news read-only; preserve immutable input, event, trade and hash data.
- Maintain matching `tasks.md` and issue checklist; only check a task after its named exact-head Actions checks pass and the run URL is recorded.
- Four logical commits by default; no merge without the newest post-ready exact-head run showing all seven jobs completed SUCCESS.

## Review Focus

- Existing global strategy-name uniqueness and immutable-definition trigger: two owners can reuse a name without a private-existence oracle; legacy ownership updates do not mutate definition inputs.
- Mixed-owner strategy/run/experiment edges: neither a cross-owner reference nor a partial attribution can persist.
- Outbox rows lacking a run FK and direct backtests lacking a run: reject wrong ancestry while accepting direct owned experiments.
- Global context revision, rank and shadow status: OIDC callers cannot infer another owner's count, position or error; #102 retains ranking ownership.
- Legacy retry after attribution, including trace descendants: ownership must remain consistent or attribution refuses an active graph.

---

### Task 1: Schema and legacy graph (OpenSpec 1.1)

**Files:** Create `migrations/versions/0013_research_ownership.py`; modify `backend/tests/integration/test_database_foundation.py` and focused ownership integration tests.

**Interfaces:** DB `owner_id` on strategy definitions, search runs, jobs, experiments and outbox; descendants inherit through FK-verified parent. Reserved `legacy:quarantine`, never an OIDC subject.

- [ ] Write integration tests for two synthetic owners, same market context, all historical roots/descendants, count/hash parity, cross-owner FK failure and migration downgrade preserving historical payloads.
- [ ] Run focused tests against pre-change schema; record the expected failures.
- [ ] Add additive Alembic upgrade/backfill, indexes and referential constraints. Preserve the existing definition immutability contract for normal writes and require proof before downgrade.
- [ ] Rerun focused tests, then relevant backend checks. Commit a schema/lineage unit.

### Task 2: Acceptance and retry ancestry (OpenSpec 1.2)

**Files:** Modify `backend/src/lab/api.py`, `backend/src/lab/strategy/persistence.py`, `backend/src/lab/search/queue.py`, `backend/src/lab/search/orchestration.py`, `backend/src/lab/search/result_events.py`, `backend/src/lab/backtest/experiments.py`; tests in `backend/tests/integration/test_search_queue.py` and `test_search_api.py`.

**Interfaces:** Existing verified `request.state.principal` stamps acceptance; worker derives from stored `search_runs.owner_id`. Outbox result owner matches both run and experiment.

- [ ] Write failing synthetic two-owner accept/retry/staged-outcome/outbox tests, including forged payload owner.
- [ ] Run tests red, implement repository-derived lineage in the fenced transaction, then run green and existing regression suites.
- [ ] Commit the acceptance/worker lineage unit.

### Task 3: Private REST reads and references (OpenSpec 1.3)

**Files:** Modify `backend/src/lab/api.py`, `backend/src/lab/strategy/persistence.py`, `backend/src/lab/search/queue.py`, `backend/src/lab/backtest/experiments.py`, `backend/src/lab/trace/persistence.py`, `backend/src/lab/leaderboard/persistence.py`; add focused API/trace tests.

**Interfaces:** Caller principal required at repository read/mutation boundary; missing or foreign ID produces the same 404 without private metadata. OIDC rank and shadow reads fail closed until #102.

- [ ] Write failing same-context list/detail/reference/trade/trace/page/pause/resume and rank/shadow tests.
- [ ] Run red, add owner predicates and parent-verified joins, run green and existing suites.
- [ ] Commit the private REST unit.

### Task 4: Offline attribution and rollback (OpenSpec 1.4)

**Files:** Add one restricted operator module under `backend/src/lab/`; add migration/attribution integration tests and update `openspec/changes/v28-scope-research-ownership/design.md` with the approved procedure.

**Interfaces:** Operator-only, explicit actor/reason/graph root and target principal; one atomic all-or-nothing transaction plus append-only audit; no HTTP claim API.

- [ ] Write failing tests for ambiguous/shared graph, unauthorized invocation, partial graph, complete claim, repeated claim and rollback preserving counts/hashes.
- [ ] Run red, implement minimum restricted transaction with auditable before/after evidence, run green and migration rehearsal on disposable data.
- [ ] Commit attribution/rollback evidence as one unit.

### Task 5: Closure gate (OpenSpec 2.1)

**Files:** Only required code, tests and approved design/spec updates; issue #100 and `tasks.md` once verified.

- [ ] Remove superseded unscoped access, debug and temporary work; inspect the diff for changes outside #100.
- [ ] Run `make spec lint typecheck unit integration build docs` in Ubuntu/Docker; record any baseline limitations honestly.
- [ ] Push and raise PR when local evidence supports it; for each task verify its named Actions checks on the exact head, record URLs, update and re-read *both* trackers.
- [ ] After all five tasks and the latest post-ready run are green on exact head, sync/archive, then merge and close #100 only under the authorized conditions.
