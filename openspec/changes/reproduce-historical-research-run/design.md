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

Shared archive code affects packaged source fingerprints → retain old revision evidence and compare same-revision runs. Too few eligible ranked rows → report null metrics and show excluded runs separately.

## Migration Plan

Validate against a disposable database first. Restore its pre-import snapshot on failure and revert display changes independently. Never clear unrelated local data.
