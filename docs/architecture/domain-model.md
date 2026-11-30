# Domain model

**Scope:** conceptual entities and invariants from the seven [delta specs](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/) and [design](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md). This is not a physical schema.

This conceptual model shows the records needed to trace a strategy from definition to experiment, trade, ranking, and news classification.

![Conceptual strategy, experiment, ranking, and news entities](../artifacts/archify/data/domain-model.png)

[Explore domain model](../artifacts/archify/data/domain-model.html) | [Archify source](../artifacts/archify/data/domain-model.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
classDiagram
  class MarketContext {symbol; timeframe; dataset range}
  class Candle {open time; OHLCV; final flag}
  class StrategyDefinition {name; immutable version; parameters}
  class Composite {child versions; policy; weights}
  class SearchRun {seed; stop conditions; progress; state}
  class Candidate {canonical identity; state}
  class Experiment {dataset hash; engine version; code revision; status}
  class Trade {side; entry; exit; fees; PnL}
  class Metrics {return; win rate; drawdown; trade count; profit factor; Sharpe}
  class LeaderboardEntry {context; rank; score}
  class NewsItem {URL; published time; crawled time; related coins}
  class Classification {label; confidence; signed score; model revision}
  class SentimentSnapshot {coin; window; generated time; distribution}
  MarketContext "1" --> "many" Candle
  StrategyDefinition "1" --> "0..*" Experiment
  Composite "1" --> "2..*" StrategyDefinition
  SearchRun "1" --> "many" Candidate
  Candidate "1" --> "0..1" Experiment
  Experiment "1" --> "0..*" Trade
  Experiment "1" --> "1" Metrics
  LeaderboardEntry "1" --> "1" Experiment
  NewsItem "1" --> "0..1" Classification
```

</details>

The diagram shows conceptual associations; a candidate may fail before creating a completed experiment, and one news item can lack a classification. Invariants: one candle identity per symbol/timeframe/open time; no duplicate final publication; immutable strategy versions; exactly one BUY/SELL/HOLD signal; at most one open simulated position; no repeated candidate within a run; no unbounded run; ranking only among comparable contexts and valid completed results; a news snapshot uses published time. Source: [market](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [strategy](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md), [backtest](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md), [search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [leaderboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md), [news](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md). The exact persistence multiplicities and historical sentiment relation need a schema decision.
