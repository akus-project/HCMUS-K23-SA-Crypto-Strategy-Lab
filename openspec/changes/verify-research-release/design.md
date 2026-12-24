# Design

## Context

Reuse inventory — Start with `backend/tests/unit/test_{strategy_engine,backtest,evaluation,search,leaderboard}.py`, `backend/tests/integration/test_{search_queue,search_service,live_candles,experiment_storage,queue_metrics}.py`, `web/src/App.test.tsx`, `docs/architecture/quality-attributes.md` and `docs/operations/local-runbook.md`. Keep the numerical examples and rehearsal sequence in `docs/final-project-plan.md`.

## Goals / Non-Goals

Verify existing behavior under substitution, replay and failure on one submission revision. This is a test and documentation change. Product fixes discovered during verification need their own scoped decisions.

## Decisions

Extend existing tests only where evidence is missing. Use independently derived examples, original and altered inputs and bounded fault trials. Exercise the production orchestration path as well as `backend/src/lab/search/service.py`. Direct random-generator construction in `api.py` and `search/orchestration.py` can block substitution. Record any dependency that prevents it and keep the task open. Do not use a mock-only success as proof. Document the current total-return stopping criterion separately from leaderboard score. Changes to either rule need approval.

Follow P1.3 for equal workload comparisons, at least three trials and separate generator versus persisted evaluation results. Use the existing architecture hub, README, runbook and linked issue for evidence. A synthetic throughput number alone cannot demonstrate durable completion. No new product files, dependencies, APIs, workflow changes or schema. Replace only stale claims and remove temporary probes.

Review the existing workspaces against `docs/design/mockups/crypto-strategy-lab-v0.2.html`, the Light/Dark tokens in `docs/design/coinbase-design.md` and `docs/design/approvals.md`. Material UI changes require a new approved mockup.

## Risks / Trade-offs

Changing inputs between trials → pin workload and Git SHA. Environment unavailable → mark the trial pending and retain previous results with their own revision. Avoid unrelated deployment claims.

## Migration Plan

Run controlled failures on disposable data, restore the pre-test snapshot and return worker counts to baseline. Revert only the affected test or documentation diff if needed.
