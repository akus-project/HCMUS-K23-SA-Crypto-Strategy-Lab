# Design

## Context

Reuse inventory — Start with `backend/tests/unit/test_{strategy_engine,backtest,evaluation,search,leaderboard}.py`, `backend/tests/integration/test_{search_queue,search_service,live_candles,experiment_storage,queue_metrics}.py`, `web/src/App.test.tsx`, `docs/architecture/quality-attributes.md` and `docs/operations/local-runbook.md`. Keep the numerical examples and rehearsal sequence in `docs/final-project-plan.md`.

## Goals / Non-Goals

Verify existing behavior under substitution, replay and failure on one submission revision. This is a test and documentation change. Product fixes discovered during verification need their own scoped decisions.

## Decisions

Extend existing tests only where evidence is missing. Use independently derived examples, original and altered inputs and bounded fault trials. Exercise the production orchestration path as well as `backend/src/lab/search/service.py`. Direct random-generator construction in `api.py` and `search/orchestration.py` can block substitution. Record any dependency that prevents it and keep the task open. Do not use a mock-only success as proof. Document the current total-return stopping criterion separately from leaderboard score. Changes to either rule need approval.

Follow P1.3 for equal workload comparisons, at least three trials and separate generator versus persisted evaluation results. Use the existing architecture hub, README, runbook and linked issue for evidence. A synthetic throughput number alone cannot demonstrate durable completion. No new product files, dependencies, APIs, workflow changes or schema. Replace only stale claims and remove temporary probes.

For the historical 2.7–2.8 follow-up, reuse `backend/src/lab/market/archive.py`
for pinned official Binance normalization and the existing
`scripts/pre_v2_{baseline,followup,search,latency,final_candle}.py` drivers.
Keep the synthetic generator-only and recorded-final-source probes separate
from historical prices. Extend only benchmark inputs and failure recording;
do not add a second archive normalizer or change runtime code. A
`scripts/__init__.py` package marker permits shared typed benchmark imports
in both direct-script and test execution. No dependencies, product APIs or
configuration surfaces are added. Retain raw measured/censored attempts,
source/image/dataset hashes and observer deadlines, excluding credentials
and raw market archives. Rejected alternative: rebuilding against #77
before historical measurement, which would confound pre-V2 evidence.
Seal the original-revision evidence before merging current main for branch
regression validation. Complete-workload claims require completed matched
trials; a censored result remains incomplete rather than receiving an
extrapolated completion time. No replacement benchmark implementation is
introduced and no product code is deleted.

Review the existing workspaces against `docs/design/mockups/crypto-strategy-lab-v0.2.html`, the Light/Dark tokens in `docs/design/coinbase-design.md` and `docs/design/approvals.md`. Material UI changes require a new approved mockup.

## Risks / Trade-offs

### Substitution acceptance batch (2.1–2.3)

Reuse #77's registered MACD and fixture prices in
`backend/tests/unit/test_strategy_engine.py`, its candidate-source registry
and downstream parity example in `test_search_orchestration.py`, and
`normalize_recorded_candles` with the recorded-format cases in
`test_market_data.py`. Extend acceptance coverage in one PostgreSQL-backed
test module and a small child-process driver under `backend/tests/integration/`.
Reuse `test_search_queue.py` definitions/search inputs and the production
queue/orchestrator, repositories, simulation, evaluation, trace and ranking
paths; no replacement business logic or dependency is permitted.

Four logical slices: catalog/persisted MACD composite/evaluation/trace;
nonzero-cursor alternate-source continuation; recorded normalization to
aggregation and actual HTTP chart/backtest parity; evidence and verification.
Use a fresh disposable PostgreSQL project, generated local credentials,
offline market source and no unscoped worker. First process commits a real
candidate and pauses at cursor 1; a separate process reads that cursor,
resumes and evaluates remaining candidates using the unchanged orchestrator.
Compare an identical random-source candidate's trades, metrics and rank.
Record PIDs, cursor, members, results and source revision. API selection of
the alternate algorithm is not claimed: seed the existing versioned queue
contract directly, without changing API semantics.

For provider parity compare the existing Binance recorded REST format with
the existing second recorded format, then ingest each through production
persistence/aggregation in a bounded fixture range. Observe the packaged
chart HTTP payload and standalone backtest result; no UI product change.
Keep fixture prices clearly synthetic recorded inputs, not a new live
provider integration. Browser observations and exact changed-file inventory
supplement assertions. Rejected alternative: infer acceptance from #77 unit
tests alone, which cannot demonstrate durable restart or HTTP payload parity.
New files are test/evidence only; no product API, configuration, schema,
migration or dependency. No runtime files are replaced or deleted.

Changing inputs between trials → pin workload and Git SHA. Environment unavailable → mark the trial pending and retain previous results with their own revision. Avoid unrelated deployment claims.

## Migration Plan

Run controlled failures on disposable data, restore the pre-test snapshot and return worker counts to baseline. Revert only the affected test or documentation diff if needed.
