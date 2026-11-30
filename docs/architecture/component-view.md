# C4 level 3 — logical components

**Scope:** component responsibilities in the proposed Python roles. Labels are logical modules, not claims about implemented files. Source: [active design decision 2](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md).

The API view shows request handling, live market ingestion, storage, and WebSocket delivery.

![Proposed API role components and dependencies](../artifacts/archify/structure/component-view-1.png)

[Explore component view 1](../artifacts/archify/structure/component-view-1.html) | [Archify source](../artifacts/archify/structure/component-view-1.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  subgraph API["FastAPI role"]
    Routes["REST routes / request models"] --> Services["Application services / consumer ports"]
    WS["WebSocket hub"]
    Ingest["Market ingest / aggregation / recovery"] --> BinanceAdapter["Binance adapter"]
    Ingest --> WS
    Services --> DBAdapter["SQL / queue adapters"]
    Ingest --> DBAdapter
    DBAdapter --> WS
  end
  BinanceAdapter -->|"Normalized OHLCV"| Binance["Binance"]
  DBAdapter --> DB[("PostgreSQL")]
```

</details>

The API owns input validation, live normalization, gap recovery, initial reads, commands and bounded WebSocket fan-out. Routes may use strategy, experiment, search, ranking and news services through public interfaces. Only the market module writes live candles. Notifications from the store are hints; clients refetch after reconnect. [Market](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [dashboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md).

The worker view shows durable job claims, bounded computation, ranking, and sentiment.

![Proposed worker role components and dependencies](../artifacts/archify/structure/component-view-2.png)

[Explore component view 2](../artifacts/archify/structure/component-view-2.html) | [Archify source](../artifacts/archify/structure/component-view-2.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  subgraph Worker["Python worker role"]
    Claim["Durable job claim / lease"] --> Search["Bounded search / random generator"]
    Claim --> Backtest["Backtest / evaluator"]
    Claim --> News["News collection / sentiment"]
    Search -->|"Candidate jobs"| Claim
    Backtest -->|"Pure analyze(context)"| Strategy["Strategy registry / composites"]
    Backtest -->|"Completed metrics"| Rank["Leaderboard ranking"]
    News -->|"Sentiment snapshot"| Strategy
    Backtest --> Process["Bounded process pool"]
    News --> Model["Separately bounded FinBERT adapter"]
  end
  Claim --> DB[("PostgreSQL")]
  Backtest --> DB
  Rank --> DB
  News --> DB
  News --> RSS["Configured RSS feed"]
```

</details>

Search generates distinct candidates and records stop progress. Backtest consumes immutable strategy definitions and historical candles, then persists trades and metrics; ranking owns the context read model. News owns normalized items, classifications and snapshots. The parent worker persists process-pool results; sockets and sessions do not cross process boundaries. A logical `Backtest → Rank` arrow names a dependency, not an approved direct call or event contract. Query/data ownership: market owns candles; strategy owns definitions; backtest owns experiments/trades; search owns runs/candidates; ranking owns leaderboard entries; news owns items/snapshots. All share PostgreSQL physically through adapters. [Backtest](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md), [leaderboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md), [news](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md).
