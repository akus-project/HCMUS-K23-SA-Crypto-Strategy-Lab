# Product use cases — bootstrap scope

**Status:** Review draft, 2026-11-29. This describes the proposed bootstrap, not an implemented product or a new UI approval. The [UI v0.2 mockup](mockups/crypto-strategy-lab-v0.2.html) is under revision; see the [approval record](approvals.md).

## Purpose and scope

Show the interactions of the single dashboard user and external information providers with Crypto Strategy Lab. The boundary includes the seven capabilities in the [bootstrap proposal](../../openspec/changes/bootstrap-crypto-strategy-lab/proposal.md). No account, order execution, prompt-to-strategy, or advanced search use cases are implied. Strategy/provider extension is a developer change, not a dashboard feature.

**Archify capability map.** It groups related use cases for presentation. The original UML below retains every actor association and include/extend relationship.

![Proposed researcher use cases and system boundary](../artifacts/archify/product/use-case-diagram.png)

[Explore use case diagram](../artifacts/archify/product/use-case-diagram.html) | [Archify source](../artifacts/archify/product/use-case-diagram.json)

<details>
<summary>Original PlantUML source</summary>

```plantuml
@startuml
left to right direction
actor "Dashboard user" as User
actor "Binance market data" as Binance
actor "Configured news provider" as NewsProvider
rectangle "Crypto Strategy Lab — proposed bootstrap" {
  usecase "View live charts" as Charts
  usecase "Select chart symbol\nand timeframe" as SelectChart
  usecase "View overlays and\ntrade markers" as Overlays
  usecase "Configure strategy\nand composite" as Configure
  usecase "Run historical backtest" as Backtest
  usecase "Inspect experiment,\nmetrics and trades" as Experiment
  usecase "Highlight selected trade" as Trade
  usecase "Run bounded search" as Search
  usecase "Observe search progress" as Progress
  usecase "Pause and resume search" as Pause
  usecase "View and sort leaderboard" as Leaderboard
  usecase "Inspect ranked result\nand its inputs" as Trace
  usecase "View news and sentiment" as News
  usecase "Use sentiment strategy" as Sentiment
  usecase "Receive market data\nand recover gaps" as Market
  usecase "Collect and analyze news" as Collect
}
User -- Charts
User -- SelectChart
User -- Overlays
User -- Configure
User -- Backtest
User -- Experiment
User -- Trade
User -- Search
User -- Progress
User -- Pause
User -- Leaderboard
User -- Trace
User -- News
User -- Sentiment
Binance -- Market
NewsProvider -- Collect
Charts ..> Market : <<include>>
Search ..> Backtest : <<include>>
Trace ..> Leaderboard : <<extend>>
Trade ..> Experiment : <<extend>>
Sentiment ..> Configure : <<extend>>
@enduml
```

</details>

## Interpretation and traceability

Actors represent roles or external systems, not people or accounts. Solid lines denote participation; `include` identifies required supporting behavior, and `extend` denotes an optional action in the context of the base use case. Collection and market reception can occur independently of a user action. The search include represents evaluation of each candidate; it does not imply the user manually launches each backtest. Links below point to proposed requirements, not implemented behavior.

| Use cases | Primary sources |
|---|---|
| Charts, independent selection, overlays and markers | [Realtime dashboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md); [market data](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md); [Realtime mockup](mockups/screens-v0.2/01-realtime-1440.png) |
| Configure and combine; use sentiment | [Strategy engine](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md); [news sentiment](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md); [Discovery mockup](mockups/screens-v0.2/02-discovery-1440.png) |
| Backtest, experiment, metrics and trade | [Backtesting](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md); [Realtime dashboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md); [Backtest mockup](mockups/screens-v0.2/03-backtest-1440.png) |
| Search, progress, pause/resume | [Strategy search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md); [Discovery mockup](mockups/screens-v0.2/02-discovery-1440.png) |
| Leaderboard and traceability | [Leaderboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md); [Backtesting](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md) |
| News, sentiment and provider | [News sentiment](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md); [News mockup](mockups/screens-v0.2/04-news-1440.png) |

The course brief, `../sources/Crypto Strategy Lab – Đồ án cuối kỳ.pdf`, sections 37 and 45–46, specifies the minimum product and demo. The source screens are examples; [the UI audit](ui-audit.md) identifies the approved direction and excludes their extension features.

## Assumptions and unresolved decisions

- “Dashboard user” is a generic actor for the single-user dashboard in the design; it introduces no role or account model.
- Use cases show capability relationships, not a guarantee that a specific mockup button is wired or that every transition has been designed.
- The mockup's “Save draft” and “Use in strategy” buttons do not define their full persistence or interaction semantics in the specs. The diagram does not assign them additional behavior.
- The specs require pause/resume and experiment traceability. The mockup shows pause/resume and the experiment detail row; the remaining placement questions are recorded in [user flows](user-flows.md#review-findings-and-open-decisions).
- Re-ranking after score changes is a system capability; who changes the formula and through which interface is unspecified. Provider and strategy registration are developer operations requiring deployment/restart, not user interactions.
