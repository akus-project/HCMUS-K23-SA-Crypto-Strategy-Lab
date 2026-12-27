# Design

## Context

Reuse inventory — Reuse `backend/tests/integration/test_binance_trace_acceptance.py` archive pins, `backend/src/lab/market/persistence.py` history checks, `backend/src/lab/backtest/experiments.py` dataset hash, `web/src/components/Backtest.tsx`, `ChartPanel.tsx` and their existing trade tests. Use `docs/design/review/historical-overlay-trace-acceptance.md` for the prior hash and `docs/operations/local-runbook.md` for setup.

## Goals / Non-Goals

Make the plan's P0.2 interval repeatable, then cross P0.3 through the packaged origin. Limit preparation to the approved local interval. Keep normal ingestion and execution semantics unchanged.

## Decisions

Move common archive validation from the test into proposed `backend/src/lab/market/archive.py` so tests and a proposed local `backend/prepare_history.py` command can share validation without importing tests at runtime. Preserve all existing assertions and use explicit runtime errors. Check pinned checksums, UTC bounds, ordering, finality, OHLCV and content identity before a single database transaction. Compare existing rows, accept identical values and abort on conflict. Verify the full readback before commit. Use the existing database connection and archive directory input. Reject a public upload endpoint because this is isolated operator tooling. Avoid modifying the live minute cursor.

After packaged routing lands, verify the plan's eleven distinct combinations on the same four IDs, live ranking, pause/resume and old-version replay. In the standalone chart, anchor only a known terminal close to its matching final bar. Preserve the true timestamp, ordinary next-open reversals and context checks. Reuse existing marker helpers where applicable. Update existing tests and runbook. No new schema, dependency or public API.

Preserve `docs/design/mockups/crypto-strategy-lab-v0.2.html`, the Light/Dark tokens in `docs/design/coinbase-design.md` and `docs/design/approvals.md`. Material UI changes require a new approved mockup.

## Risks / Trade-offs

### PR #72 continuation on current Backtest

Khoa approved the current-layout edit/search correction at 20:07 ICT on
2026-12-25; the approval and Figma-importable base are recorded in
`docs/design/approvals.md`. Keep `web/src/components/Backtest.tsx` and the
shared `ExperimentChart.tsx`; do not restore the removed workbench. Reuse the
existing form, saved-definition list, and `POST /api/strategy-definitions`
optional `strategy_id` to append an immutable version. Edit prefills name and
parameters, locks the type, and Cancel restores the create draft/focus.
Preserve old-version selection, preset and replay.

The search response already uses `id`, `state`, `tested`,
`current_candidate`, `failure_count`, and `stop_reason`; adapt the UI to that
contract, including pause/resume and effect-owned polling cancellation after
body decoding. Offload the search preflight dataset hash in the existing
threadpool before opening the queue connection. This retains synchronous
range validation and the exact hash without changing API, schema, ranking,
or proxy timeout. Reuse `ChartPanel`'s terminal-close alignment for the
shared ExperimentChart and filter candles to the result context; keep real
trade timestamps and ordinary next-open exits.

No new runtime files or dependencies; add regressions to the existing
Backtest, ChartPanel, market-data and API tests and a focused shared-chart
test. Reject transplanting the obsolete workbench and its layout/tests.
The old packaged evidence is tied to `f8ef6bc`; new-branch local evidence
and unavailable Docker/browser/CI gates must be reported separately.

Shared archive code affects packaged source fingerprints → retain old revision evidence and compare same-revision runs. Too few eligible ranked rows → report null metrics and show excluded runs separately.

## Migration Plan

Validate against a disposable database first. Restore its pre-import snapshot on failure and revert display changes independently. Never clear unrelated local data.

## Approved first slice: tasks 1.1–1.3

Implementation order (Khoa approved proceeding; no 2.x implementation):

1. Add failure-first archive/range validation tests, then extract the existing
   pinned reader into `backend/src/lab/market/archive.py`. Keep trace assertions
   and skip behavior unchanged.
2. Add transaction/conflict/readback tests, then `backend/prepare_history.py`.
   Validate before connecting; insert missing keys without overwriting, compare
   complete readback inside the transaction, and roll back on any difference.
3. Test the actual command and normal experiment endpoint on disposable PostgreSQL.
   Import the pinned source twice; compare 25,920 bars, canonical hash and minute
   cursor. Reject incomplete ranges and create short/full-range experiments.
4. Update `docs/operations/local-runbook.md` with empty-volume setup and safety
   boundaries; retain exact verification evidence. Make four logical local commits.

No new dependencies, schema, runtime configuration, upload API or ingestion changes.
Reject using live upsert for preparation because it overwrites conflicts.
All task checkboxes remain unchecked until their named Actions checks pass.
Include the new command in the existing Makefile format/lint/typecheck paths;
otherwise its location outside `src/` would omit it from the normal quality gates.
Mount only `Makefile` read-only in the existing Compose validator so the gate
coverage regression runs through the real test entry point. No runtime service
configuration or CI workflow changes.

New files in this slice: `backend/src/lab/market/archive.py` (shared validation),
`backend/prepare_history.py` (explicit local command),
`backend/tests/unit/test_archive.py`, `backend/tests/unit/test_prepare_history.py`,
and `backend/tests/integration/test_history_preparation.py` (regressions and opt-in
real command/API trials). The trace test's duplicate reader is removed, not its
acceptance assertions. No files or APIs are otherwise removed.

Local evidence is recorded in
`docs/design/review/history-preparation-acceptance.md` (new review record).
Khoa explicitly approved a task 1.3 optimization after the full-range normal API
request timed out. Reuse `strategy/domain.py`'s existing `_CandleHistoryView`
unconditionally in `backtest/engine.py`, after its unchanged finite-positive
input validation. Reject a new cache, strategy window truncation or longer
timeouts: none is needed and each would add behavior or obscure the failure.

Add `backend/tests/unit/test_simulation_prefix.py`: compare ordinary execution to
the tuple constructor reference across four built-ins, majority/weighted
composites and deterministic reversal signals, with three fee/slippage settings.
Compare signals, all trades/equity, metrics, immutable retained prefixes and
future-bar exclusion. Replace only the tuple-storage assertion in the existing
trace tests with matching prefix values, sharing and boundary assertions.

Keep `ENGINE_VERSION`, source-revision hashing, the original archived code
revision and replay fingerprint unchanged. Because engine file bytes necessarily
change, admit only the new exact verified-equivalent replay fingerprint alongside
the original pin in `backtest/trace.py`; do not normalize hashed source, skip
files, accept arbitrary old revisions or bypass provenance checks. Re-run
archived/current replay and unknown-fingerprint rejection. This preserves
execution, ranking and strategy semantics; chart/packaged UI work remains excluded.
Also retain the exact known main package revision
`94cca5c87d1d0656e55dda26c12770e5a8da1bbdc3bf2fa76a4cdbf33d3ec9c8`
as an archived revision behind the same exact-fingerprint guard: it was verified
from the unchanged main snapshot, not inferred from a version label. Unknown
revisions remain rejected.

Verification order: red/green prefix tests; matched baseline/candidate worker
startup and database-stall trials; bounded before/after pinned-data measurements;
actual short/full/repeated HTTP requests; focused and broader local gates.
Keep failures and skipped trials visible. Four local commits group archive
validation, transactional preparation, approved engine/replay optimization, and
runbook/verification evidence respectively. No push or remote tracker edits.
