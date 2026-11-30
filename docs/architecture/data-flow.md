# Data flow

**Purpose:** identify sources, transformations, destinations and transport without prescribing a message broker. Source: [active design decisions 3–10](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md).

**Archify presentation views.** The market, experiment, and news paths are separated for readability. The original diagram below retains all cross-path flows.

![Market data Archify diagram](../artifacts/archify/data/data-flow-market.png)

[Explore market data](../artifacts/archify/data/data-flow-market.html) | [Archify source](../artifacts/archify/data/data-flow-market.json)

![Experiments and ranking Archify diagram](../artifacts/archify/data/data-flow-experiments.png)

[Explore experiments and ranking](../artifacts/archify/data/data-flow-experiments.html) | [Archify source](../artifacts/archify/data/data-flow-experiments.json)

![News and sentiment Archify diagram](../artifacts/archify/data/data-flow-news.png)

[Explore news and sentiment](../artifacts/archify/data/data-flow-news.html) | [Archify source](../artifacts/archify/data/data-flow-news.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  B["Binance HTTP + WebSocket"] -->|"Raw candles"| A["API market adapter: normalize, deduplicate, aggregate"]
  A -->|"OHLCV / final state"| D[("PostgreSQL candles")]
  A -->|"Live update, in process"| H["API WebSocket hub"]
  D -->|"Historical dataset"| T["Worker: strategy + backtest + evaluation"]
  T -->|"Trades, metrics, input identity"| E[("Experiments / trades")]
  S["Worker: bounded search"] -->|"Durable candidate jobs"| J[("PostgreSQL jobs")]
  J -->|"Claimed work"| T
  E -->|"Completed valid metrics"| R["Ranking"]
  R -->|"Context Top-K"| L[("Leaderboard read model")]
  L -->|"Transient notify, then read"| H
  F["Configured RSS"] -->|"Feed entries"| N["Worker: normalize + FinBERT analyze"]
  N -->|"Items, labels, snapshots"| ND[("News / sentiment")]
  ND -->|"Stored reads"| H
  H -->|"WebSocket updates"| W["React dashboard"]
  D -->|"REST initial read"| W
```

</details>

The dashboard also sends REST commands through the API (see [logical view](logical-view.md)); arrows to the dashboard here focus on result delivery. The worker writes to PostgreSQL through context-owned adapters. `NOTIFY` is not the authoritative record. Inference must have a separate capacity bound from backtests. Dataset hashes, strategy versions, parameters, fees, seed, engine version and code revision make experiment inputs traceable. The missing point-in-time sentiment identity is an open design issue. [Market](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [backtest](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md), [news](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md).
