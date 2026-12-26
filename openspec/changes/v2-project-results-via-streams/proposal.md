# Proposal

## Why

A shadow outbox proves atomicity, but ranking still shares the search commit's visible-writer failure domain. The selected target uses independent, recoverable projection without making the broker authoritative.

## What Changes

- Relay committed result pointers to Redis Streams with at-least-once delivery, and consume them with an independently restartable projector and PostgreSQL reconciliation.
- Transfer each canary context from synchronous to projector-owned rank writes without dual ownership; expose source/projected revisions and stale reads, including broker outages.
- Bound relay/consumer work, quarantine unsupported events, and compare PostgreSQL-only projection against broker cost/recovery before broader cutover.
- No search command/candle bus, cache-aside, Kafka, new UI presentation without mockup approval, general event sourcing or unrelated upgrades.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `result-events`: bounded delivery, redrive and repair.
- `leaderboard`: projector-owned eventually consistent rank for switched contexts, with honest stale reads.

## Impact

New Redis runtime dependency and deployment role, outbox relay/projector, context owner metadata and revision-aware rank reads; dependency/schema/API/deployment approvals required before implementation. Evidence: `Analyze Code / integration`, `build`, `security`, `docs`. Depends on V2.3 shadow parity; #48 Azure work is separate.
