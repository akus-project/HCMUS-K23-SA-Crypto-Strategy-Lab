# Issue #62 Research Acceptance Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Port the remaining applicable #62 regressions onto PR #72's current layout and open a four-commit review PR, without claiming unverified packaged acceptance.

**Architecture:** Keep Backtest/Discovery/ExperimentChart and the existing API. Align terminal markers in the shared chart, offload search preflight hashing, reconcile search lifecycle to the server contract, and append versions using the existing Backtest form.

**Tech Stack:** React, TypeScript, Vitest, Lightweight Charts, Python 3.12, FastAPI, pytest.

**Spec:** `openspec/changes/reproduce-historical-research-run/specs/realtime-dashboard/spec.md`, `openspec/specs/strategy-engine/spec.md`, `openspec/changes/redesign-backtest-discovery-flow/design.md`.

## Global Constraints

- Exactly four logical commits based on `5e02f25`; preserve the original dirty worktree.
- No new dependency, endpoint, schema, UI layout, proxy timeout, Docker/WSL restart, or weakened tests.
- Leave #62 and OpenSpec tasks unchecked until their named CI and runtime acceptance pass.
- The current-layout edit approval is recorded in `docs/design/approvals.md`.

## Review Focus

- A forced close at midnight maps only to its matching 23:55 candle, not the next or nearest bar.
- Another symbol/timeframe cannot supply a marker or contaminate the selected result chart.
- A stale poll body cannot replace a pause/resume response after effect cleanup.
- Edits append a version without changing the selected old version or the create draft on Cancel.
- Search status fields from the real API drive the controls and visible counts.

---

### Task 1: Chart markers and approval

**Files:** `docs/design/approvals.md`, change metadata/design, `web/src/market/marketData.ts`, `web/src/components/ExperimentChart.tsx`, `web/src/components/ChartPanel.tsx`, relevant chart/Backtest/Discovery tests.

**Interfaces:** Share `tradeExitOpenTime(trade: StoredTrade, timeframe: SupportedTimeframe): number`; ExperimentChart receives only candles matching the selected experiment.

- [ ] Write tests for terminal close, ordinary exit, different context and selected result; run focused Vitest and observe the missing marker/context failure.
- [ ] Implement shared mapping/context filter with the existing chart lifecycle; run focused tests green.
- [ ] Commit as `fix(charts): align terminal exits in current views (#62)`.

### Task 2: Search preflight hash

**Files:** `backend/src/lab/api.py`, `backend/tests/unit/test_api.py`.

**Interfaces:** Reuse `run_in_threadpool(dataset_hash, history)` before the queue connection; leave response and hash unchanged.

- [ ] Add ASGI preflight regression asserting the hash runs off-loop before queue access; run it red.
- [ ] Make the smallest API change; run it green and the feasible backend unit tests.
- [ ] Commit as `fix(search): offload preflight dataset hash (#62)`.

### Task 3: Search response and stale work

**Files:** `web/src/components/Backtest.tsx`, `web/src/components/Backtest.test.tsx`.

**Interfaces:** API response `id`, `state`, `tested`, `current_candidate`, `failure_count`, `stop_reason`; existing `POST /api/search-runs/{id}/pause|resume`.

- [ ] Add failing observable tests for created/paused/resumed/polled status and a delayed poll body.
- [ ] Adapt the existing status UI and guard disposed response bodies, without new timers; run focused tests green.
- [ ] Commit as `fix(search): honor run state and discard stale polls (#62)`.

### Task 4: Immutable edit and review evidence

**Files:** `web/src/components/Backtest.tsx`, `web/src/components/Backtest.test.tsx`, approval/change docs and scoped review record.

**Interfaces:** Existing optional `strategy_id` on `POST /api/strategy-definitions`; retain `strategy_id:version` keys and Backtest presets.

- [ ] Add failing keyboard Edit/Cancel and Save new version tests; assert old version is selectable and preset/replay still targets it.
- [ ] Implement minimal form interaction; run focused tests green.
- [ ] Run serial offline web/backend tests, lint, format, typecheck, build, spec and docs gates; report blockers rather than waive them.
- [ ] Self-review full staged diff, scan for secrets, check duplicate PR, commit as `fix(backtest): append saved strategy versions (#62)`.
- [ ] Push only this branch and open a non-draft PR using `Refs #62`; report URL, SHA, four commits and pending CI/runtime gates.
