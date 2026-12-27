# Process view

**Scope:** logical interaction sequences. The API, worker, durable queue and synchronous ranking exist, but diagram `alt` branches are not proof of every failure scenario. The implemented [orchestration](../../backend/src/lab/search/orchestration.py) refreshes rank in the result transaction; independent event projection belongs only to [ADR-009](adr/009-durable-events-proposal.md). Sources: [user flows](../design/user-flows.md), [archived design](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md), and [requirements map](README.md#requirements-map).

## Live chart and recovery

The live-chart sequence follows subscription, candle delivery, disconnect, and recovery.

![Proposed live-chart subscription and recovery sequence](../artifacts/archify/process/process-view-1.png)

[Explore process view 1](../artifacts/archify/process/process-view-1.html) | [Archify source](../artifacts/archify/process/process-view-1.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
sequenceDiagram
  actor U as User
  participant W as Dashboard
  participant A as API / market
  participant B as Binance
  participant D as PostgreSQL
  U->>W: Select one chart symbol/timeframe
  W->>A: GET historical candles, subscribe via WebSocket
  A->>D: Read normalized candles
  D-->>A: Ordered OHLCV
  A-->>W: Initial candles and live subscription
  B-->>A: Live candle update or close
  A->>D: Upsert base/aggregate candles
  A-->>W: In-progress or final candle
  alt Unsupported context
    A-->>W: Identified request error
  else Stream disconnect
    A-->>W: Stale status, retain last candles
    A->>B: Reconnect and backfill missing range
    A->>D: Idempotent upsert
    A-->>W: Current state, clear stale status
  end
```

</details>

The API owns normalization and gap recovery. Other charts keep their selections; a single failed symbol must not halt healthy ones. The five-second close target is in the market spec, with no measured evidence.

## Backtest, search and ranking

The search/backtest sequence follows job creation, bounded execution, persistence, and ranking.

![Proposed search, backtest, and ranking sequence](../artifacts/archify/process/process-view-2.png)

[Explore process view 2](../artifacts/archify/process/process-view-2.html) | [Archify source](../artifacts/archify/process/process-view-2.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
sequenceDiagram
  actor U as User
  participant W as Dashboard
  participant A as API
  participant D as PostgreSQL jobs/data
  participant R as Worker / search
  participant P as Bounded process pool
  participant K as Ranking
  U->>W: Choose strategy/context and stop condition
  W->>A: Submit backtest or bounded search
  alt Invalid range or no stop condition
    A-->>W: Validation error, no experiment or run
  else Accepted
    A->>D: Persist request/job
    A-->>W: Run/experiment identifier
    R->>D: Claim job and read immutable inputs
    R->>P: Submit pure, serializable backtest input
    P-->>R: Trades and metrics or failure
    alt Candidate succeeds
      R->>D: Commit experiment, trades and progress
      R->>K: Completed metrics (logical handoff)
      K->>D: Update context leaderboard
      D-->>A: Notify changed state
      A-->>W: Progress/leaderboard update
    else Candidate fails
      R->>D: Record failure and continue if possible
      A-->>W: Failure count/state
    end
  end
```

</details>

Search skips duplicate candidates, respects a bound, and preserves progress over pause/resume. The orchestrator's scheduling relative to backtest workers is unresolved; this sequence does not assert a direct call to ranking. Backtest signal at candle close and execution at next open are selected. End-of-data liquidation is inconsistent in the design and remains open.

## News and sentiment

The news sequence follows collection, classification, and snapshot delivery.

![Proposed news collection and sentiment sequence](../artifacts/archify/process/process-view-3.png)

[Explore process view 3](../artifacts/archify/process/process-view-3.html) | [Archify source](../artifacts/archify/process/process-view-3.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
sequenceDiagram
  participant F as Configured RSS feed
  participant N as Worker / news
  participant M as Bounded FinBERT adapter
  participant D as PostgreSQL
  participant A as API
  actor U as User
  F-->>N: Feed items
  N->>D: Normalize and deduplicate by URL
  N->>M: Classify article text
  alt Inference succeeds
    M-->>N: Label, confidence, signed score, model revision
    N->>D: Store classification and time-window snapshot
  else Provider or model fails
    N->>D: Retain item unclassified, record failure
  end
  U->>A: View news/sentiment
  A->>D: Read items, distribution, snapshot
  D-->>A: Stored view or neutral zero when no recent news
  A-->>U: News state, market/backtest remain available
```

</details>

The design chooses `ProsusAI/finbert` as a planned adapter. A failed classification must not be converted into a fabricated neutral item. Historical point-in-time use of snapshots remains unresolved.
