# Design

## Context

Reuse inventory: `docs/architecture/refinement-verification.md`, `docs/final-project-plan.md`, `docs/operations/local-runbook.md`, `backend/tests/integration/test_search_queue.py`, `test_leaderboard.py`, `test_news_sentiment.py`, `test_live_candles.py`, `backend/tests/unit/test_observability.py`. #64 owns old-engine goldens and the final rehearsal.

## Goals / Non-Goals

Tie new architecture evidence to the implemented revision and hand off to #64 without creating another defense owner. No code behavior, dependency, API or schema changes.

## Decisions

- Execute fixed-seed datasets and recorded feed/model fixtures with separately labeled real inference; capture exact image/commit, dataset hash, host, PostgreSQL state, warmup and three trials per comparison. Compare W=1/W=4, one/three search workers, one/two model roles and one/two concurrent runs. Reject synthetic generation as evidence of evaluated-backtest throughput.
- Run 100 actual candidate evaluations, two concurrent 500-candidate runs and a 2×100 submission burst during 50 classifications, feed timeout and projector restart; report admitted/accepted/failed/discarded identities, latency distributions, PostgreSQL/Redis/CPU/RSS/lag, and rank reconciliation. Separate optional 5,000-read/s stress from required 100/1,000-read/s measurements; never extrapolate 100,000/day without a sustained run and assumptions.
- Capture rollback/recovery timelines and seven-driver/eight-question mapping as bounded records, link to #64 rather than editing or completing its baseline tasks. Failures and non-run trials are recorded as such.

## New surface and removal

New files: stage-specific fixture drivers and evidence report under existing architecture/operations documentation as justified by each stage; no new runtime files, dependencies, public APIs or migrations. Replace stale target-is-current claims only after evidence. Remove disposable benchmark probes after recording reproducible commands.

## Risks / Trade-offs

Host unavailable → mark evidence pending, never substitute projections. Broker overhead exceeds benefit → recommend PG-only fallback and keep Streams cutover unchecked. UI stale state needs approved mockup; backend measurements alone do not certify browser presentation.

## Migration Plan

Use disposable local data, restore baseline and worker counts after trials. Retain raw measurements and failed attempts with revision IDs; supply links to #64 for its separately owned rehearsal. No deployment migration.
