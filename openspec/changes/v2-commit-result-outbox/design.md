# Design

## Context

Reuse inventory: `backend/src/lab/search/orchestration.py`, `backend/src/lab/backtest/experiments.py`, `backend/src/lab/leaderboard/persistence.py`, `backend/src/lab/search/queue.py`, `backend/tests/integration/test_experiment_storage.py`, `test_leaderboard.py`, `test_search_queue.py`. ADR-009 records the current transactional refresh and selected staging.

## Goals / Non-Goals

Prove atomic result/event identity and shadow parity without changing the visible leaderboard's single-writer semantics. A broker, stream and new UI are later slices.

## Decisions

- In the fenced candidate transaction, persist experiment/trades/metrics, progress, per-context monotone source revision and one unique `ResultCommitted.v1` outbox pointer. No event for a failed or discarded candidate; duplicate lease completion is a no-op. Reject publish-before-commit and `NOTIFY` as the authoritative event: neither survives the commit gap.
- Shadow projector polls PostgreSQL and recomputes context-scoped ranking from experiments using existing eligibility/score/tie rules. Compare shadow rows to the synchronous rank without mutating the visible table. Reject dual visible writers: an in-flight comparison cannot safely resolve ownership.
- Store source and shadow projected revisions independently and expose them on the staged read/diagnostic path with stale when behind. The existing immediate rank read remains the legacy owner until V2.4 cutover; do not describe shadow lag as the current user-facing leaderboard's lag.

## New surface and removal

Proposed new schema: unique `(run_id,index)` accepted result, `(context_id,source_revision)` and outbox event ID; separate shadow projection/revision. New files: migration (approval-gated), bounded shadow projector entrypoint and integration fault fixtures. New runtime dependencies: none. Public API: additive revision/stale metadata for staged projection reads. Existing `refresh_context` remains for visible legacy owner; no deletion until cutover.

## Risks / Trade-offs

Shadow rebuild adds read/write load → cap per-context work and measure locks. Historical results lack event revisions → bounded backfill with explicit provenance, not fabricated original event time. Schema migration/rollback must preserve committed events; obtain approval before modifying migrations or public API.

## Migration Plan

Add compatible tables, backfill contexts and read-only comparison, then shadow fresh results. Roll back shadow processing without touching visible synchronous ranking; retain outbox/revision history. Verify parity and restore before considering V2.4.
