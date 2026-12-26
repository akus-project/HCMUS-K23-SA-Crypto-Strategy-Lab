# Proposal

## Why

Candidate completion currently recomputes ranking in its result transaction. Separating projection safely first requires a committed result and durable projection intent to share one transaction, with a PostgreSQL-only shadow comparator before introducing a broker.

## What Changes

- Atomically record accepted experiment, progress, context revision and a pointer-only result event; record no event for invalid or speculative work.
- Build a PostgreSQL-only shadow rank projection from committed experiments and compare it with the existing synchronous rank on old and new contexts without two writers owning the same visible ranking.
- Surface source/projected revision and staleness for the staged read path; retain committed experiment lookup during shadow failure.
- No Redis, synchronous-writer cutover, UI stale indicator, invented consumer, unrelated cleanup or dependency upgrade.

## Capabilities

### New Capabilities

- `result-events`: transactional result identity and durable projection intent.

### Modified Capabilities

- `leaderboard`: observable source/projected revision in the staged projection read path.

## Impact

PostgreSQL result/outbox schema and context-scoped shadow rank storage; schema/API approval required before implementation. Evidence: `Analyze Code / unit`, `integration`, `docs`. Depends on ordered accepted-result identity from earlier V2 stages and preserves legacy synchronous ownership until parity.
