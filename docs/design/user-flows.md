# Product user flows — bootstrap scope

**Status:** Review draft, 2026-11-29. The flows interpret proposed behavior and the historical v0.1 design; they do not approve new layouts or claim implementation. The current UI v0.2 revision is awaiting approval. Rectangles are actions or states, diamonds are decisions, arrows indicate possible flow, and endpoints describe outcomes. Unspecified interactions are identified below instead of being prescribed.

## 1. Overall navigation

**Purpose and scope:** Relate the four approved workspaces and their major outcomes. The arrows show possible navigation, not a mandatory sequence.

The overview connects the four approved workspaces with result and trade inspection.

![Proposed navigation between four product workspaces](../artifacts/archify/product/user-flows-1.png)

[Explore user flows 1](../artifacts/archify/product/user-flows-1.html) | [Archify source](../artifacts/archify/product/user-flows-1.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    Start([Open dashboard]) --> Nav{Choose workspace}
    Nav --> RT[Realtime: view charts]
    Nav --> DS[Discovery: configure strategies and search]
    Nav --> BT[Backtest: run or inspect a result]
    Nav --> NW[News: view articles and sentiment]
    RT --> Nav
    DS --> Nav
    BT --> Nav
    NW --> Nav
    DS -->|Run backtest| BT
    DS -->|Select ranked result| Result[Inspect experiment and inputs]
    Result --> Trades[View metrics and trades]
    Trades --> Highlight[Highlight matching trade on chart]
```

</details>

**Nodes and relationships:** The four workspace nodes are the tabs in the mockup. The result and trade nodes are required outcomes; their exact transition or presentation is not established by the mockup. Sources: [UI mockup](mockups/crypto-strategy-lab-v0.2.html), [UI audit](ui-audit.md), [leaderboard: Entry traceability](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md), and [dashboard: Trade selection](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md). Whether the selected leaderboard result opens the Backtest screen is unresolved.

## 2. Realtime charts

**Purpose and scope:** Show independent chart selection, live updates, overlays and recovery.

The realtime flow follows chart selection, live updates, and recovery.

![Proposed realtime chart selection and recovery flow](../artifacts/archify/product/user-flows-2.png)

[Explore user flows 2](../artifacts/archify/product/user-flows-2.html) | [Archify source](../artifacts/archify/product/user-flows-2.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    A([Open Realtime]) --> B[Choose symbol and timeframe for a chart]
    B --> C{Supported request and data loads?}
    C -->|No| E[Show request or load error; do not show unrelated data]
    E --> B
    C -->|Yes| D[Show candles and aligned volume; mark missing volume]
    D --> F[Receive live updates without page reload]
    F --> G{Stream available?}
    G -->|No| H[Keep last candles and show stale state]
    H --> I[Reconnect and recover missing candles]
    I -->|Updates resume| F
    G -->|Yes| J{Select strategy result?}
    J -->|No| F
    J -->|Yes| K{Symbol and timeframe match?}
    K -->|Yes| L[Show selected indicators and signal markers]
    K -->|No| M[Do not show mismatched signals]
    L --> B
    M --> B
```

</details>

**Nodes and relationships:** One chart's selection does not reload the other charts; the dashboard supports up to four. Recovery and stale display apply to the affected stream; other streams continue. Sources: [realtime dashboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md), [market data](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [Realtime screen](mockups/screens-v0.2/01-realtime-1440.png). Loading and empty designs are called for by the [UI workflow](figma-workflow.md), but exact behavior for an empty historical response remains unspecified.

## 3. Strategy configuration and bounded discovery

**Purpose and scope:** Show selecting strategies, combining them and running, monitoring or pausing a bounded search.

**Archify setup view.** The original flow below retains search progress, pause/resume, failure, and completion paths. See also the [search run lifecycle](../architecture/state-machines.md#search-run).

![Proposed strategy setup and bounded discovery flow](../artifacts/archify/product/user-flows-3.png)

[Explore user flows 3](../artifacts/archify/product/user-flows-3.html) | [Archify source](../artifacts/archify/product/user-flows-3.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    A([Open Discovery]) --> B[Select registered strategies and parameters]
    B --> C{Combine strategies?}
    C -->|Yes| D[Select at least two and a majority or weighted policy]
    C -->|No| E[Use a single strategy for backtesting]
    D --> F[Choose random search and at least one stop condition]
    E --> BT([Continue to Backtest])
    F --> G{Stop condition supplied?}
    G -->|No| H[Reject run with clear error]
    H --> F
    G -->|Yes| I[Generate candidate, backtest, evaluate and rank]
    I --> J[Show run state, current candidate, tested and failure counts]
    J --> K{Run state or action}
    K -->|Pause| P[Paused; retain progress]
    P -->|Resume| I
    K -->|Candidate fails but run can continue| Q[Record failure and continue]
    Q --> I
    K -->|Stop condition reached| R[Completed; show final count and results]
    K -->|Failure prevents progress| S[Run failed]
    K -->|Continue| I
    R --> T[View context leaderboard]
```

</details>

**Nodes and relationships:** The generator skips duplicate candidates, and resume does not retest completed candidates. Missing strategy input produces HOLD; changing parameters creates a new version. An individual strategy can be backtested; whether a single selection is valid as a *search space* is not explicitly specified. Sources: [strategy engine](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md), [strategy search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [Discovery screen](mockups/screens-v0.2/02-discovery-1440.png). Placement and details of pause/resume and stop-condition controls remain open.

## 4. Backtest and trade inspection

**Purpose and scope:** Show the user-requested simulation, outcomes and selection of a trade.

The backtest flow follows a request through result and trade inspection.

![Proposed backtest and trade inspection flow](../artifacts/archify/product/user-flows-4.png)

[Explore user flows 4](../artifacts/archify/product/user-flows-4.html) | [Archify source](../artifacts/archify/product/user-flows-4.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    A([Open Backtest or choose Run backtest]) --> B[Choose strategy, symbol, timeframe, date range, capital, fees and slippage]
    B --> C{Range valid and sufficient candles?}
    C -->|No| D[Reject request; no experiment record]
    D --> B
    C -->|Yes| E[Simulate and record experiment inputs and results]
    E --> F{Result}
    F -->|Completed| G[Show metrics and trade list]
    F -->|No trades| H[Show defined empty-result metrics]
    F -->|Failed| I[Exclude failed result from leaderboard]
    G --> J{Select trade?}
    J -->|Yes, matching chart| K[Highlight entry and exit]
    J -->|Different symbol or timeframe| L[Do not highlight on this chart]
    J -->|No| M([Review result])
    K --> M
    L --> M
```

</details>

**Nodes and relationships:** Signals use a closed candle and execute at the next open; fees and slippage apply on entry and exit. A result records dataset identity, strategy version and parameters, execution assumptions, seed, engine version and code revision. Sources: [backtesting](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md), [dashboard: Trade selection](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md), [Backtest screen](mockups/screens-v0.2/03-backtest-1440.png). Failure presentation, progress and the exact way to inspect all recorded inputs are not specified. Net P/L and other metrics follow the existing design, not fictional values shown in the mockup.

## 5. Leaderboard and experiment traceability

**Purpose and scope:** Show comparable results, sorting and the inspection of the evidence behind a rank.

The leaderboard flow follows context ranking to a traceable experiment.

![Proposed leaderboard and experiment traceability flow](../artifacts/archify/product/user-flows-5.png)

[Explore user flows 5](../artifacts/archify/product/user-flows-5.html) | [Archify source](../artifacts/archify/product/user-flows-5.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    A([Open leaderboard]) --> B[Select symbol, timeframe and dataset range]
    B --> C{Valid completed results exist?}
    C -->|No| D[No ranked entries]
    C -->|Yes| E[View Top-K, score and metrics]
    E --> F{User action or update}
    F -->|Sort by supported metric| G[Show reordered stored results]
    G --> F
    F -->|New experiment completes| H[Update ranking without reload]
    H --> F
    F -->|Select entry| I[Show experiment, strategy version, parameters and dataset]
    I --> J[Review metrics and trades]
```

</details>

**Nodes and relationships:** Different contexts are not mixed; failed, incomplete or invalid results are excluded. The default K is 10, and a requested K is configurable. Score ties use return, drawdown, then completion time. Score changes re-rank stored results without rerunning backtests; no user control for changing the formula is specified. Sources: [leaderboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md), [backtesting](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md), [Discovery screen](mockups/screens-v0.2/02-discovery-1440.png). Empty-state copy, controls for K and dataset context, and entry-detail presentation need design review.

## 6. News and sentiment

**Purpose and scope:** Show the user-visible news and sentiment outcomes, including isolated provider and classifier failures.

**Archify presentation view.** The original flow below distinguishes successful classification, unclassified items, empty windows, and provider failure.

![Proposed news and sentiment flow](../artifacts/archify/product/user-flows-6.png)

[Explore user flows 6](../artifacts/archify/product/user-flows-6.html) | [Archify source](../artifacts/archify/product/user-flows-6.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    P([Configured provider supplies news]) --> Q[Collect, normalize and store; deduplicate]
    Q --> R{Classification succeeds?}
    R -->|Yes| S[Classify and aggregate by coin and published-time window]
    R -->|No| T[Keep item without sentiment; continue other processing]
    U([Open News]) --> V[View news and sentiment for coin and window]
    S --> V
    T --> V
    V --> W{News published within window?}
    W -->|No| Y[Neutral zero snapshot; zero counts and percentages]
    W -->|Yes| C{Classification available?}
    C -->|Yes| X[Show sentiment snapshot and distribution]
    C -->|No| F[Show stored items as unclassified; report model failure]
    X --> Z{Article available and selected?}
    Y --> Z
    F --> Z
    Z -->|Yes| Detail[View article details]
    Z -->|No| END([Review news state])
    Detail --> END
    Q -->|Provider unavailable| ERR[Report news failure; charts and backtests continue]
```

</details>

**Nodes and relationships:** Collection is background activity, not a user-started crawl. A neutral zero snapshot applies when there is no news in the window; an item that failed classification remains unclassified. The exact response when news exists but no item has a classification is unspecified beyond retaining the items and reporting failure. The distribution and snapshot are required; the exact controls for choosing coin and window are unresolved. A sentiment strategy can be selected as part of strategy configuration, but the semantics of the mockup's “Use in strategy” button are not specified. Sources: [news sentiment](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md), [News screen](mockups/screens-v0.2/04-news-1440.png), [proposal](../../openspec/changes/bootstrap-crypto-strategy-lab/proposal.md).

## Review findings and open decisions

1. **UI states and controls:** The requirements include pause/resume, candidate failure count, stop conditions, Top-K, metric sorting, dataset context, traceability, and several error/empty/stale states. The approved static screens do not clearly demonstrate all of them. Decide their presentation through the existing [UI approval workflow](figma-workflow.md) before frontend work that materially changes the mockup.
2. **Search space:** The search spec requires combinations and registered strategies, but does not explicitly say whether a one-strategy search is valid. The flow does not decide this.
3. **No-trade metrics versus ranking:** Backtesting defines profit factor and Sharpe as null in some cases, while the leaderboard excludes entries lacking required metrics. Clarify whether defined nulls are valid ranking values, and how sorting treats them; do not assume no-trade results are ranked. See the [decision gate](../architecture/decision-gates.md#deferred-decisions).
4. **Realtime data versus volume gaps:** Market data requires OHLCV on every returned historical candle, whereas the dashboard describes rendering a candle with missing volume. Clarify when that UI state can occur and which contract applies. See the [decision gate](../architecture/decision-gates.md#deferred-decisions).
5. **Sentiment and historical reproducibility:** The sentiment strategy uses a timestamped snapshot, but the artifacts do not clearly specify historical, point-in-time sentiment inputs and their identity for a reproducible backtest. Define how look-ahead is prevented before relying on those results. See the [decision gate](../architecture/decision-gates.md#deferred-decisions).
6. **Mockup-only actions:** “Save draft”, “Open source”, “Use in strategy”, the focus control and some command-bar elements appear in the mockup, but their complete behavior is not established by the delta specs. These diagrams do not infer persistence, navigation, or additional functionality.
7. **Course examples and scope:** The course illustrates additional timeframes and advanced strategies; its explicit MVP is narrower. The proposal selects BTCUSDT/ETHUSDT and 1m/5m/15m/1h/4h; prompt/URL strategies, SMC, Wyckoff, stop loss and take profit are outside this change. Source-screen examples do not override that scope.
8. **Planning and evidence:** the active change has a three-workstream [`tasks.md`](../../openspec/changes/bootstrap-crypto-strategy-lab/tasks.md), mirrored in [Issue #1](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/1). PR3 implements the seven named Actions jobs, and tasks 0.1-2.3 are checked against source, local Ubuntu/Docker verification, and passing run 46566897072. Business-feature task boxes remain unchecked until their own evidence is available, as required by `AGENTS.md`.

These findings are questions for the stated capability gates, not changes to the requirements or the mockup. The final-candle closure question has been resolved in the backtesting spec and ADR-006. The course materials also include an individual architecture exercise and lectures on product development and event-driven architecture; they inform the need to explain decisions and trade-offs but do not add user flows by themselves.
