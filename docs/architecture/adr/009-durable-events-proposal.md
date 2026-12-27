# ADR-009 (proposed): transactional result events and recoverable projection

**Status:** chosen *target* for review, not the current implementation. Extends [ADR-002](002-postgres-queue.md) and [ADR-007](007-websocket-backpressure.md); requires a later approved schema, dependency/deployment design, OpenSpec delta and issue. [Target](../refinement-proposal.md) and [verification](../refinement-verification.md). Do not mistake the [course §34 event examples](../../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) for mandatory event sourcing of every update.

## Rationale and selected deployment

On baseline main, [candidate completion](../../../backend/src/lab/search/orchestration.py) writes experiment/trades, runs [`refresh_context`](../../../backend/src/lab/leaderboard/persistence.py), advances search and acknowledges a leased job in one PostgreSQL transaction. This keeps correctness simple but makes a ranking rebuild/slow refresh part of the search commit's critical path. `NOTIFY` is only a lossy refetch hint. The **chosen evolution** removes projector execution from the search commit, emits a durable result event by transactional outbox, and runs an independently restartable/scalable leaderboard projection process. Redis Streams consumer groups carry result notifications; PostgreSQL is still authoritative for accepted jobs, committed experiments, event log and rank materialization. **No search commands or candle ticks move to Redis.**

Select Redis Streams over RabbitMQ/Kafka/managed bus for a *bounded local demonstration*: one additional service already supported in many Docker/Azure topologies, consumer groups, pending-entry reclaim and bounded stream retention, without Kafka partition operations or RabbitMQ topology/ack setup for one event family. **Not** because it is universally more durable or faster. A PostgreSQL-only polled outbox/projector is a viable lowest-operations comparator and safe rollback; use it if running Redis is not feasible or measured fan-out/recovery gains are absent. RabbitMQ would be preferable for mature DLQ/routing, a managed bus for operated availability, Kafka for long-retention multi-consumer replay; none is justified by a single context-rank projector. Redis AOF/replication settings and retention must be explicitly reviewed for a deployment; *PG outbox + reconciliation*, not Redis alone, is the loss-recovery guarantee.

### Event and command contract

| Boundary | Contract and invariant |
| --- | --- |
| Search command | `SearchRequested(run_id, pinned_inputs, admission_limits)` persisted with PostgreSQL job/lease; `pause_requested` and cancel/deadline also in PG. No broker ack can imply a result exists. |
| Result commit | For accepted successful candidate `(run_id,index)`, insert exactly one immutable `experiment_id`, trades/metrics and atomic candidate progress; advance **context** `source_revision` monotonically and insert one outbox row with `event_id`, `aggregate_type='leaderboard_context'`, `context_id`, `context_revision`, event type/version and result pointer. No event for speculative/discarded or failed candidate; failures still have durable job outcome. One transaction; uniqueness on `(run_id,index)` and `(context_id,context_revision)`. This is a **proposed** data/API surface. |
| `ResultCommitted.v1` | `{event_id, event_type, schema_version, context_id, context_revision, experiment_id, run_id, candidate_index, occurred_at}`. Canonical context identifies symbol/timeframe/UTC start/end plus the existing ranking formula/eligibility scope; **do not** include metrics, candles, secrets, arbitrary provider fields or subscriber user IDs. Schema v1 immutable; unknown version quarantined, not silently parsed. |
| Relay | Claim unpublished PG outbox rows with lease/attempts; publish to `result-committed` Redis Stream, then mark delivered only after Redis acknowledges `XADD`. Crash before mark can duplicate; Redis loss can require re-publication. Do not declare outbox finalized merely because stream retention expired. Reconcile PG source/projected revisions independently of relay flags. |
| Projector | Separate process/group; `XREADGROUP`/pending reclaim; each event triggers a **context-scoped PG recomputation** using existing score/eligibility/tie rules, not arithmetic on event order. Serialize per context (transaction lock), capture consistent source revision `r` and materialize rank rows + `projected_revision=r` atomically. Record event receipt/idempotency if useful; `XACK` only after commit. Repeated/lower revisions are no-ops; a gap may safely recompute from *all committed* experiments and fast-forward to `r`, recording the gap. Different contexts can proceed independently. |
| Client read/hint | Return committed `source_revision`, projected `projected_revision`, `stale = projected < source`; rank read is **eventually consistent**, experiment lookup is immediately committed. Show stale state or explicit unavailable status; no phantom rank or claim of linearizable projection. `NOTIFY`/WebSocket messages contain a context/revision hint only; client refetches after drops, duplicates, reconnect and projector catch-up. |

```mermaid
sequenceDiagram
    participant W as Fenced search worker
    participant P as PostgreSQL
    participant R as Relay
    participant S as Redis Stream
    participant L as Independent leaderboard projector
    participant B as Browser
    W->>P: Commit experiment + progress + context revision + outbox
    P-->>W: Committed experiment ID (not ranked yet)
    R->>P: Claim pending outbox with lease
    R->>S: XADD ResultCommitted.v1
    S-->>R: Stream ID
    R->>P: Mark published; crash may duplicate
    L->>S: Read group / reclaim pending
    L->>P: Lock context; recompute rank + projected revision
    P-->>L: Commit
    L->>S: XACK after PG commit
    B->>P: Read ranking + source/projected revisions
    P-->>B: Rows and stale indicator
    Note over P,L: Reconciler compares revisions, repairs gaps or Redis loss
```

**Stream ordering is not a business invariant.** Redis groups do not guarantee that two distinct consumers process a context in revision order; per-context PG serialization and full recomputation make duplicates, reordering and partial redelivery harmless. No two projectors own a *rank context* concurrently; multiple replicas may own different contexts. Avoid a global rank lock that makes independent recovery nominal. Ranking rebuild of a hot context can be expensive: measure lock/DB cost, use bounded context batches, schedule reconciliation without starving search transactions, and split large contexts only with an explicit ranking-consistency design.

## Recovery and bounded operation

| Injection | Required observable response |
| --- | --- |
| Search worker crashes before transaction | PG lease expires; candidate may be recomputed; unique `(run_id,index)` prevents two accepted results. No event without committed result. |
| Worker crashes after commit | Job/result/outbox remain committed; redelivery sees accepted identity and does not duplicate progress, experiment or event. |
| Relay crashes before/after `XADD`, before PG mark | Outbox lease expires; duplicate publish possible, projector idempotent. Unpublished age alarm identifies stall. |
| Projector dies after rank commit before `XACK` | Pending entry reclaimed; projected revision already at/above target; safe duplicate, ack after verified PG state. |
| Redis down, stream trimmed, or replay gap | PG writes continue with bounded outbox backlog (admission/throttling on exhausted storage), rank reads are marked stale. Reconciler scans source vs projected revision, rebuilds missing contexts from experiments, replays outbox/pending entries; never treat a missing stream ID as result loss. Redis restoration need not re-run backtests. |
| Bad/unknown event | Bounded retry/backoff; quarantine with event ID and reason, alert; other contexts continue; same context stays stale until repaired/reconciled. Manual redrive retains original identity and schema. |
| PostgreSQL down | No accepted commands/results or projection commits; health unavailable rather than zero lag; no `XACK` for uncommitted rank. Resume claims/reconcile when DB returns. |
| Model/news down | Sentiment jobs stall visibly, technical search/ranking/market run independently within their own resource budgets; no guessed neutral classification. |

Run a **bounded** relay and consumer loop: cap batch, DB connections, Redis pending entries/retry attempts, outbox bytes and retention; alert on oldest unpublished age, oldest unprojected revision/age, pending age, quarantined count, duplicate redelivery and rank rebuild latency. Set *proposed trial* thresholds and budgets in [verification](../refinement-verification.md), then size retention to exceed outage plus repair window; do not promise that a trimmed stream alone can replay history. Metrics use fixed labels, correlation IDs in structured logs/traces. The reconciler periodically compares source vs projected revisions even if Redis says delivered; it runs at startup and after broker recovery and has an operator-triggered bounded rebuild. Keep audit/provenance of the rank rebuild's source revision.

## Trade-offs, compatibility and rollback

| Option | Consequence |
| --- | --- |
| Retain synchronous rank refresh in search transaction | Least operational complexity, strong immediate rank visibility; search latency and rank failure are coupled. **Keep for legacy runs and rollback** until new path passes parity/recovery drills. |
| PG outbox + PG polling projector only | Durable independent consumer without Redis; fewer services, but polling/replay/fan-out contend on PG. **Benchmark comparator**; acceptable fallback, not a failure of architecture. |
| **Chosen PG outbox + Redis Streams + independent projector** | Strongest controlled demonstration of publish gap, consumer isolation and replay/lag; extra process, Redis failure mode, eventual leaderboard and reconciliation work. |
| Dual-write PG and Redis, or `NOTIFY`/PubSub as durable work | Acknowledged result can vanish or publish before commit; **reject**. |
| General event sourcing, Kafka, per-step events | Replay/retention/ordering and operations dwarf this one result-consumer problem; **reject** for this target. |

**Staged cutover:** (1) compatible schema for context source/projected revisions and outbox, unique logical result identity; keep existing synchronous rank writes and record a verifiable shadow event; (2) backfill context revisions and compare independent shadow projector output to current rank/tie order for known fixtures; (3) enable relay/stream/consumer on a canary context, verify duplicate/crash/Redis-loss repair and lag, then switch those contexts to projector-owned writes; (4) gradually enable more contexts while old path remains for legacy runs. **Never let synchronous writer and projector update one context at once**; context ownership switches transactionally with a rebuild/read check. Rollback stops new projector ownership, drains/fences consumers, reconciles all accepted experiments, restores synchronous rank refresh for new results and keeps historical outbox rows for audit; do not delete records or abandon unprojected results. Schema rollback requires compatibility with retained events; old clients must tolerate revision/stale fields or use an approved versioned response. Existing [OpenSpec leaderboard spec](../../../openspec/specs/leaderboard/spec.md) describes current read behavior; eventual rank semantics and API fields need explicit approval before implementation. No schema, broker, dependency or service is added in this PR.
