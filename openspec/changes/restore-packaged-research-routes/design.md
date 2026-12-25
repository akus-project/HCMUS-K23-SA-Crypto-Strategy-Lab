# Design

## Context

Reuse inventory — `web/server.mjs` owns the production allowlist and upstream lifecycle. `web/src/server.test.mjs` already tests a loopback API and WebSocket upgrades. Match the requests in `web/src/components/{BuildRunWorkbench,Backtest,Discovery}.tsx` with `backend/src/lab/api.py`. `web/vite.config.ts` explains why development bypassed the defect.

## Goals / Non-Goals

Restore only methods consumed by research workspaces. Preserve the existing trace, candle, news, leaderboard, static and live behavior. No general proxy or new API.

## Decisions

Extend the existing path and method checks for GET strategies, GET/POST strategy-definitions and experiments, POST search-runs, GET a run and POST its pause/resume actions under `/api`. Retain query encoding, JSON content type, request body, upstream statuses and validation details. Restrict dynamic segments to the existing ID formats. Keep unrelated GETs at 404 and disallowed writes at 405. Forwarding the whole prefix would also expose unrelated endpoints.

Use the current bounded upstream lifecycle and disconnect handling. Avoid automatic POST retries on timeout. Check measured experiment latency before proposing a different deadline. Exercise both the packaged Node server and the real Docker app, since the root smoke test checks only availability. Replace incomplete matching in place. No new files or dependencies.

Preserve `docs/design/mockups/crypto-strategy-lab-v0.2.html`, the Light/Dark tokens in `docs/design/coinbase-design.md` and `docs/design/approvals.md`. Material UI changes require a new approved mockup.

## Risks / Trade-offs

Timeout after commit → check persisted experiments before resubmission. Accidental route widening → negative method and near-match tests with zero upstream calls.

## Migration Plan

Rebuild only the web image. Revert its routing diff or restore the preceding web image if earlier reads or upgrades regress. No data migration.
