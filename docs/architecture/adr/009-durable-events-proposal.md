# ADR-009 (proposed): authoritative state first, events only with a consumer

**Status:** proposed for review, not accepted or implemented. Refines [ADR-002](002-postgres-queue.md) and [ADR-007](007-websocket-backpressure.md); does not replace the approved PostgreSQL queue or commit to Redis. The [course §34 event names](../../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) are examples, not an order to publish every intermediate state.

## Context

The [existing durable queue](../../../backend/src/lab/search/queue.py) stores search jobs with `SKIP LOCKED`, leases, attempts and bounded retry; trace jobs have their own persistence. [Experiment/trade storage](../../../backend/src/lab/backtest/experiments.py) is transactional, and ranking materializes a read model. [`LISTEN/NOTIFY`](../data-flow.md) is an ephemeral *hint to refetch*; a lost listener cannot be the only keeper of an accepted job, a finalized candle or a ranked result. The [evolution roadmap](../evolution-roadmap.md) already sets conditional broker/cache gates; this ADR supplies delivery ownership and a rejection test, not a competing roadmap.

## Decision proposed

**Phase-1 target:** keep PostgreSQL authoritative for accepted commands, candidate progress, leases, immutable experiments, rank read model, closed candles and versioned sentiment. A worker claim has a fenced owner; completion must recheck the lease and commit one logical result/progress change in a short transaction. At-least-once *attempts* are acceptable; duplicate delivery and crash after computation before commit must not create two experiments or double progress. Retryable infrastructure errors use bounded backoff and an exhausted terminal state visible to operators; a domain-invalid candidate has a distinct outcome and must not be infinitely retried. A WebSocket/`NOTIFY` consumer reads current committed revision/state; dropped, delayed, reordered or repeated hints trigger refetch, not contradictory state. During PostgreSQL outage, return unavailable/stale status and preserve already loaded UI data with a stale marker; do not claim durable acceptance or fresh data. A feed/model outage must not fill backtest worker slots or rewrite existing sentiment.

```mermaid
sequenceDiagram
    participant API as API / browser
    participant PG as PostgreSQL (authority)
    participant W as Fenced worker
    API->>PG: Validate and commit bounded search request + job
    PG-->>API: Accepted run ID
    W->>PG: Claim lease and frozen inputs
    W->>W: Evaluate candidate (bounded CPU)
    W->>PG: Check owner, commit result + progress + rank
    PG-->>API: Optional NOTIFY hint (may be lost)
    API->>PG: Refetch current run / rank revision
    Note over W,PG: Crash before commit → reclaim; duplicate claim → fenced no-op
```

**Only if a new independently operated consumer needs a durable delivery contract** (for example a gateway beyond one API process, or a separately deployed ranking service), propose a small transactional outbox for the named event and its owner. Write business state and outbox record in the same PostgreSQL transaction; bounded relay publishes after commit with at-least-once delivery, stable event ID/aggregate ID/revision and retained event schema. The consumer records a processed ID or uses an equivalent natural-key unique constraint in the same transaction as its effects; stale aggregate revision cannot overwrite a newer one. On relay crash after publish but before ack, republish is safe. On consumer crash after effect but before ack, duplicate is safe. Backlog/retry age, poison-message quarantine, controlled redrive and retention must be measurable. Until a specific consumer and recovery budget are approved, an outbox is overhead and no table or process is proposed for implementation.

**Redis Streams/broker is a *later separate gate***, not the outbox itself and not a replacement for business state. Start with repeated same-input PostgreSQL tuning and safe worker scaling; compare queue age, claim contention, connection pressure, WAL/IO and commit latency with the approved workload. If a durable broker has a measured advantage or genuinely independent consumers need replay, compare Redis Streams consumer groups with a managed queue/RabbitMQ and continued PostgreSQL leasing: redelivery, ordering per run, visibility/lease fencing, bounded lag, data retention, operator recovery, and extra host/service cost. With an outbox, PostgreSQL remains the source of truth; a Redis flush/outage must be recoverable from authoritative uncompleted work. Do not dual-write PG + Redis in a request transaction, or treat Redis Pub/Sub as a durable job queue.

## What not to emit

Open-candle update and UI progress can be coalesced in bounded memory; only final persisted identity and current revision matter after reconnect. Do not event-source candle streams, every indicator sample, or every backtest step for a one-user demo. Keep rank read-model updates colocated with their accepted result until a measured need for independent consumers makes eventual consistency worth the added reconciliation. An event type without a bounded consumer, owner, recovery rule, and observable result is not a design improvement.

## Alternatives and decision test

| Option | Outcome and cost | Decision |
| --- | --- | --- |
| Current PostgreSQL leases plus refetch hints | One durable dependency; DB contention/shared outage; existing recovery tests apply | **Retain** for course MVP. Prove commit fencing, retry, fairness and eventual client refetch. |
| Transactional outbox on PostgreSQL | Eliminates committed-state/publish gap for a genuinely separate consumer; adds schema, relay and duplicate handling | **Defer** until specific consumer and replay need. |
| Redis Streams as primary job truth | Consumer groups and throughput; PG/Redis consistency, retention and outage recovery become harder | **Reject** as primary truth. Consider only after measured queue gate and explicit recovery design. |
| Redis Pub/Sub or `NOTIFY` as only job store | Simpler dispatch | **Reject**: lost listeners mean lost accepted work. |
| Microservices for every capability | Independent deployment | **Reject** without operational capacity and measured failure containment benefit; shared PostgreSQL would still couple them. |

**Approval gate for any later event migration:** one controlled crash at every state/publish/ack boundary, duplicate and out-of-order replay, a total Redis outage if used, a database outage, bounded drain/re-drive, and a reconciled count of accepted requests, terminal results, rank updates and remaining work. Capture measured baseline and after state; rollback requires draining in-flight deliveries and compatibility of stored event versions. A new outbox, broker, table, service, runtime configuration, or CI workflow requires its own approved design and issue; this PR adds none.
