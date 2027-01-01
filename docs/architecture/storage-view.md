# Storage view

**Status:** historical logical ERD from the [archived design data model](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md), not the physical schema. PostgreSQL migrations now contain capability tables for candles, definitions, experiments, jobs, ranking and news. See [migrations](../../migrations/versions/) for the implemented schema; ERD keys below are illustrative, not a claim that only an empty Alembic baseline exists.

The logical ERD groups proposed PostgreSQL records by ownership; it is not a migration or final physical schema.

![Proposed logical PostgreSQL entity relationship diagram](../artifacts/archify/data/storage-view.png)

[Explore storage view](../artifacts/archify/data/storage-view.html) | [Archify source](../artifacts/archify/data/storage-view.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
erDiagram
  CANDLES {
    string symbol
    string timeframe
    timestamp open_time
    decimal open
    decimal high
    decimal low
    decimal close
    decimal volume
    boolean is_final
  }
  STRATEGY_DEFINITIONS {
    uuid id
    string name
    int version
    json parameters
  }
  EXPERIMENTS {
    uuid id
    uuid strategy_id
    string dataset_hash
    string status
    json metrics
  }
  TRADES {
    uuid experiment_id
    int sequence
    string side
    decimal pnl
  }
  SEARCH_RUNS {
    uuid id
    int seed
    string state
    json stop_conditions
  }
  SEARCH_CANDIDATES {
    uuid id
    uuid run_id
    string canonical_hash
    string state
  }
  JOBS {
    uuid id
    string type
    string state
    int attempts
    timestamp run_after
  }
  LEADERBOARD_ENTRIES {
    uuid experiment_id
    string context
    decimal score
    int rank
  }
  NEWS_ITEMS {
    uuid id
    string canonical_url
    timestamp published_at
    timestamp crawled_at
  }
  SENTIMENT_RESULTS {
    uuid news_id
    string label
    decimal confidence
    decimal score
    string model_revision
  }
  SENTIMENT_SNAPSHOTS {
    uuid id
    string coin
    timestamp window_start
    timestamp generated_at
  }
  STRATEGY_DEFINITIONS ||--o{ EXPERIMENTS : used_by
  EXPERIMENTS ||--o{ TRADES : produces
  EXPERIMENTS ||--o| LEADERBOARD_ENTRIES : may_rank
  SEARCH_RUNS ||--o{ SEARCH_CANDIDATES : tests
  SEARCH_CANDIDATES o|--o| EXPERIMENTS : may_produce
  NEWS_ITEMS ||--o| SENTIMENT_RESULTS : may_have
```

</details>

Market owns candles; strategy owns immutable definitions; backtest owns experiments/trades; search and platform own runs/candidates/jobs; ranking owns derived leaderboard entries; news owns items/classifications/snapshots. Planned uniqueness: candle `(symbol, timeframe, open_time)`, strategy `(name, version)`, canonical news URL, candidate hash within a run. A completed experiment and its trades require consistent commit; ranking follows committed metrics and may lag. Job claims use `FOR UPDATE SKIP LOCKED`, leases, retries and idempotent completion. SQLAlchemy models remain adapters, not domain objects. Cross-context read access is through public ports. Exact foreign keys, indexes, nullable metric representation, retention and migration order remain design details to validate before implementation. [Market](../../openspec/specs/market-data/spec.md), [backtest](../../openspec/specs/backtesting/spec.md), [leaderboard](../../openspec/specs/leaderboard/spec.md).

**Target V2.8 logical delta; do not interpret the ERD above as a migration.** Internal principal identity `(issuer,subject)` resolves to an opaque owner ID; new definitions, runs, candidates/jobs, experiments, outbox and rank rows carry owner lineage. Trades and traces inherit owner from their experiment and must be joined through it; no stand-alone foreign experiment lookup. The private ranking uniqueness and revision key include `(owner,symbol,timeframe,dataset_start,dataset_end)`; do not reuse global context counters for two users. Durable idempotency receipts key `(owner,command,key)` with digest, accepted ID/status and bounded retention, committed with the job. In a separately approved migration, quarantine all existing ownerless graphs under one legacy principal, count/reconcile immutable results and projection rows, then enforce non-null ownership and scoped indexes/FKs before public traffic. A restricted worker claims work for its persisted owner; API credentials cannot bypass owner checks. Existing data and events must not be deleted, guessed onto an OIDC subject, or rewritten to retrofit a fake historical event. See [migration/rollback](security-v2-8.md#migration-and-rollback-of-existing-research) and [ADR-010](adr/010-multi-user-security-proposal.md).
