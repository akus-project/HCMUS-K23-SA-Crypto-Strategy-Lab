# Design

## Context

Reuse inventory: `backend/src/lab/leaderboard/persistence.py`, `backend/src/lab/search/orchestration.py`, `backend/src/lab/platform/market_websocket.py`, `backend/src/lab/observability.py`, `backend/tests/integration/test_leaderboard.py`, `test_search_queue.py`, `docs/operations/local-runbook.md`. Consume V2.3's approved outbox and shadow revision model. ADR-009 specifies the target event path.

## Goals / Non-Goals

Independent result projection, bounded redelivery and transparent lag while PostgreSQL remains the command/result/rank source of truth. No Redis dependence for technical search acceptance.

## Decisions

- Relay leases unpublished PostgreSQL outbox rows, publishes small `ResultCommitted.v1` pointers with `XADD`, then marks published. Acknowledged Redis delivery is not a commit of the experiment. Redis Streams is selected for a local bounded replay trial; PostgreSQL-only polling remains the measured fallback. Reject PubSub/`NOTIFY` as durable transport.
- Projector uses group delivery/pending reclaim, per-context serialized full recomputation from committed experiments and atomic projected revision + rank write. Ack only after database commit. A lower revision or duplicate does not regress projection; gap triggers recomputation. Two replicas share one consumer group; no invented second business consumer.
- Reconciler compares PostgreSQL source/projected revisions at startup, periodically and after broker recovery, regardless of stream retention/published flags. Bound batch/retry/pending/backlog; poison events are quarantined with IDs and redrive, not dropped as success.
- Switch context ownership transactionally after shadow parity; only one visible writer per context. Return committed experiments even when rank is stale; hints cause refetch. Browser stale presentation is deferred until a Figma-importable mockup and approval record exist.

## New surface and removal

New runtime dependency: Redis client/Redis Streams instance (explicit approval gate; no versions presumed). New files: bounded relay/projector/reconciler entrypoints and PostgreSQL+Redis fault fixtures; migration and deployment wiring require approval. Public API: source/projected revision and stale on switched-context rank reads, additive to legacy reads with an approved compatibility plan. Replace synchronous `refresh_context` only for switched contexts; retain legacy fallback and outbox history.

## Risks / Trade-offs

Redis down/trimmed → source revisions and PostgreSQL reconciliation recover without rerunning backtests; throttle on bounded backlog exhaustion. Hot-context recompute → measure locks/lag; choose PostgreSQL-only alternative if broker overhead is not justified. Old client unaware of staleness → gate cutover on compatibility or approved versioned response. Single PostgreSQL failure remains shared.

## Migration Plan

Approve dependency, retention and operational owner first. Compare shadow PG-only and Streams path on identical pinned fixtures; canary one context, fence old writer, rebuild/read revision and switch owner atomically. Roll back new ownership after fencing consumers and reconciling, restore synchronous new writes, preserve events and committed experiments. UI work stops without separate approved mockup (`docs/design/approvals.md`); no design tokens or mockup approved for a V2 stale indicator yet.
