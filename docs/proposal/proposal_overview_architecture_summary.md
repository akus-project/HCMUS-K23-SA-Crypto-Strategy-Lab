# Crypto Strategy Lab: Architecture Summary

- **Purpose:** A single-user research dashboard for market data, news, strategy composition, reproducible backtests, and rankings.
- **Evaluation focus:** Architecture quality rather than trading profitability.
- **Decision:** Python/FastAPI revision approved on 2026-11-29.
- **Authority:** The archived proposal defines scope, the eight living capability specs under `openspec/specs/` define behavior, and the archived `design.md` records implementation choices.

## Stack and Runtime Boundaries

- React, TypeScript, Vite, and Lightweight Charts form a thin frontend.
- One Python package/image provides an API role and a worker role. FastAPI/Uvicorn owns
  HTTP/WebSocket delivery; the API role owns the single live Binance ingester.
- PostgreSQL stores candles, versions, experiments, trades, search state, durable jobs,
  leaderboard entries, news, and sentiment. SQLAlchemy and async psycopg implement storage.
- Workers use bounded process execution for backtests and separate bounded capacity for
  sentiment. Strategies, simulation, and evaluation never run in UI components.
- Docker on Ubuntu remains the local environment; Azure remains the cloud choice.
  Exact setup commands, package versions, and Azure deployment are not yet established.

**Archify presentation views.** The combined topology is shown as container and worker component views. The original source below retains all connections.

![Proposed dashboard, API, worker, and PostgreSQL containers](../artifacts/archify/structure/logical-view.png)

[Explore c4 container view](../artifacts/archify/structure/logical-view.html) | [Archify source](../artifacts/archify/structure/logical-view.json)

![Proposed worker role components and dependencies](../artifacts/archify/structure/component-view-2.png)

[Explore worker component view](../artifacts/archify/structure/component-view-2.html) | [Archify source](../artifacts/archify/structure/component-view-2.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    Binance[Binance REST and WebSocket] --> Market[API role: market adapter and ingestion]
    Market --> DB[(PostgreSQL)]
    Market --> Hub[API role: WebSocket hub]
    UI[React dashboard] -->|REST commands and queries| API[FastAPI]
    API --> DB
    Hub -->|Candles and state updates| UI
    Registry[Pure strategies and explicit registry] --> Search[Worker: bounded random search]
    Search -->|Persist candidates and jobs| DB
    DB -->|Claim durable jobs| Dispatcher[Worker dispatcher]
    Dispatcher --> Pool[Bounded backtest process pool]
    Pool -->|Trades and metrics| Dispatcher
    Dispatcher -->|Commit results and ranking| DB
    DB -.->|NOTIFY then refetch| Hub
    RSS[English RSS provider] --> News[Worker: news adapter and storage]
    News --> DB
    News --> Model[Separately bounded FinBERT inference]
    Model -->|Versioned sentiment and snapshots| DB
    DB -->|Frozen dataset and available context| Dispatcher
```

</details>

- **API role:** Owns Binance ingestion, REST endpoints, and WebSocket fan-out.
- **Worker role:** Runs search, durable jobs, and bounded backtests. Runtime sentiment inference is deferred until a production caller and its model/runtime proposal are approved.
- **PostgreSQL:** Stores state and durable work; notifications follow committed changes.
- **Process boundary:** Pool results return to the parent; in-memory queues and event dispatchers are process-local.

## Feature Breakdown

**Archify presentation view.** The original source below retains the complete topology and wording.

![MVP capability tree Archify diagram](../artifacts/archify/capabilities/proposal-feature-tree.png)

[Explore mvp capability tree](../artifacts/archify/capabilities/proposal-feature-tree.html) | [Archify source](../artifacts/archify/capabilities/proposal-feature-tree.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart TD
    Lab[Crypto Strategy Lab] --> Market[Market and charts]
    Lab --> Strategies[Strategy composition]
    Lab --> Discovery[Search and backtesting]
    Lab --> Results[Leaderboard and trades]
    Lab --> News[News and sentiment]
    Market --> Charts[Four independent charts]
    Strategies --> Signals[BUY / SELL / HOLD]
    Discovery --> Runs[Bounded random search]
    Results --> Trace[Experiment and trade details]
    News --> Sentiment[Sentiment strategy]
```

</details>

- **Market and charts:** Historical and live candles feed independently selected chart contexts.
- **Strategy composition:** Technical and sentiment strategies produce signals individually or in composites.
- **Discovery:** Random search evaluates candidates within explicit limits.
- **Results:** The leaderboard links rankings to experiments and trade markers.
- **News:** Classified articles produce snapshots and sentiment signals.

## Market Data and Dashboard Flow

**Archify presentation views.** The data path and recovery lifecycle are shown separately. The original source below retains the aggregation and REST branches.

![Market data flow Archify diagram](../artifacts/archify/data/data-flow-market.png)

[Explore market data flow](../artifacts/archify/data/data-flow-market.html) | [Archify source](../artifacts/archify/data/data-flow-market.json)

![Proposed market stream recovery states](../artifacts/archify/process/state-machines-2-market.png)

[Explore market recovery lifecycle](../artifacts/archify/process/state-machines-2-market.html) | [Archify source](../artifacts/archify/process/state-machines-2-market.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
    Binance[Binance REST and stream] --> Adapter[Market provider adapter]
    Adapter --> Base[Normalize 1m candles]
    Base --> Aggregate[Aggregate 5m / 15m / 1h / 4h]
    Aggregate --> Store[(PostgreSQL candles)]
    Aggregate --> Hub[WebSocket hub]
    Hub --> Charts[Independent dashboard charts]
    Store --> API[Historical REST API]
    API --> Charts
    Adapter --> Recovery[Reconnect and gap backfill]
    Recovery --> Base
```

</details>

- The adapter normalizes BTCUSDT and ETHUSDT data; stored candle identities prevent duplicates.
- Each chart receives its selected context. Disconnections leave the latest candles visible with a stale indicator.

## Strategy Composition

**Archify presentation view.** Four technical strategies are grouped in the image. The original source below names each one.

![Strategy composition Archify diagram](../artifacts/archify/capabilities/proposal-strategy-composition.png)

[Explore strategy composition](../artifacts/archify/capabilities/proposal-strategy-composition.html) | [Archify source](../artifacts/archify/capabilities/proposal-strategy-composition.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
    Context[Market and sentiment context] --> Individual[Registered strategies]
    Individual --> MA[Moving average]
    Individual --> RSI[RSI]
    Individual --> BB[Bollinger Bands]
    Individual --> SR[Support / resistance]
    Individual --> Sentiment[Sentiment]
    MA & RSI & BB & SR & Sentiment --> Composite[Majority or weighted composite]
    Composite --> Signal[BUY / SELL / HOLD]
    Signal --> Engine[Backtest engine]
```

</details>

- Strategies consume supplied context and remain independent of database and network access.
- Missing required input returns HOLD; majority ties return HOLD. Definitions and parameters are versioned.

## News and Sentiment Flow

**Archify presentation view.** The original source below retains the complete topology and wording.

![News data flow Archify diagram](../artifacts/archify/data/data-flow-news.png)

[Explore news data flow](../artifacts/archify/data/data-flow-news.html) | [Archify source](../artifacts/archify/data/data-flow-news.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
    Feed[English RSS feed] --> Provider[News provider adapter]
    Provider --> Articles[(Normalized news)]
    Articles --> Model[FinBERT inference]
    Model --> Scores[Label, confidence, signed score]
    Scores --> Snapshot[Published-time snapshot and distribution]
    Snapshot --> UI[News dashboard]
    Snapshot --> Strategy[Sentiment strategy]
```

</details>

- Confidence is distinct from signed direction; neutral classifications use a zero signed score.
- Articles remain stored without a sentiment result if inference fails. Empty windows produce neutral snapshots.

## Functional Modules

| Module | Documented MVP behavior |
|---|---|
| Market data | BTCUSDT and ETHUSDT; 1m base candles aggregated to 5m/15m/1h/4h; historical backfill, reconnect, gaps, deduplication, and symbol failure isolation |
| Dashboard | Up to four independent charts, volume, overlays, signals, entry/exit markers, matching-trade highlighting, stale and error states |
| Strategy contract | Pure BUY/SELL/HOLD decisions from supplied context; missing required inputs return HOLD |
| Registry | Explicit startup registration and immutable definitions; new code requires deployment/restart |
| Composite strategies | Majority with tie-to-HOLD and weighted scores with configurable thresholds |
| Search | Seeded random candidates, deduplication, explicit stop conditions, progress, pause/resume, and candidate failure isolation |
| Backtesting | One simulated long/short position; next-candle-open execution; reversals, fees, slippage, final close, and reproducible trades |
| Evaluation | Total return, net P/L, win rate, maximum drawdown, trade count, profit factor, and Sharpe; documented empty/null cases |
| Leaderboard | Context-scoped Top-K (default 10), documented score and tie-breaks, raw metrics, sortable views, and re-ranking without rerunning backtests |
| News | One English RSS provider, normalized articles, canonical-URL deduplication, published/crawl timestamps, and provider failure isolation |
| Sentiment | Pretrained financial classification, signed score separate from confidence, published-time snapshots and distributions, plus a sentiment strategy |

## Search, Backtest, and Ranking Flow

**Archify presentation view.** The original source below retains the complete topology and wording.

![Proposed search, backtest, and ranking sequence](../artifacts/archify/process/process-view-2.png)

[Explore search and backtest sequence](../artifacts/archify/process/process-view-2.html) | [Archify source](../artifacts/archify/process/process-view-2.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
sequenceDiagram
    actor User
    participant API as API
    participant DB as PostgreSQL
    participant Worker as Worker
    participant Pool as Backtest pool
    User->>API: Start bounded search
    API->>DB: Save run and stop conditions
    Worker->>DB: Persist candidates and jobs
    Worker->>DB: Claim durable job
    Worker->>Pool: Submit bounded backtest
    Pool-->>Worker: Trades and metrics
    Worker->>DB: Commit experiment and ranking
    DB-->>API: Notify after commit
    API-->>User: Push progress and leaderboard
```

</details>

- The sequence shows one candidate; the worker repeats within the run’s configured stop conditions.
- PostgreSQL holds durable progress. Reconnecting clients refetch state and expired work can be reclaimed.

1. A user starts a search for a symbol, timeframe, frozen dataset, seed, and stop limits.
2. The worker generates unique candidates from registered strategies and parameters and
   persists them before queuing durable backtest jobs.
3. A dispatcher claims jobs with bounded in-flight work, loads the inputs, and submits
   picklable inputs to process workers. Strategies perform no I/O.
4. Simulation emits trades; the evaluator computes metrics independently of strategy type.
5. The parent commits experiment/trade results and updates the context's leaderboard.
6. PostgreSQL notifies the API, which pushes changes over WebSocket. Reconnecting clients
   refetch state; missing a notification does not lose the experiment.
7. The loop stops at a configured candidate, time, or no-improvement limit. Pause stops
   new submissions; persisted progress and expired-job recovery avoid losing completed work.

No search runs without a stop condition. One failed candidate or news/model failure
must not stop unrelated charts or technical backtests.

## Ranking and Reproducibility

- **Ranking context:** Symbol, timeframe, and dataset range; default Top-K is 10.
- **Score:** Normalize return, win rate, and risk before applying weights 0.5, 0.2, and 0.3; exact formulas are in `design.md`.
- **Tie-breaks:** Higher return, lower drawdown, then earlier completion.
- **Experiment record:** Strategy version and parameters, dataset hash and range, fees, slippage, seed, engine version, code revision, trades, and metrics.
- **Sentiment trace:** Record model and score-mapping versions. The sentiment strategy reads snapshots rather than calling the model.

## MVP Boundaries and Approved UI

| Area | MVP | Extensions |
|---|---|---|
| Markets | BTCUSDT, ETHUSDT, Binance | More symbols or exchanges |
| Strategies | Four technical strategies, composites, sentiment | MACD, SMC/Wyckoff, runtime hot-loading |
| Search | Bounded random search and durable jobs | Domain-guided, genetic, Bayesian, LLM search |
| Trading | Simulated long/short backtests | Real-money execution, configurable sizing, leverage, margin, funding, stop-loss, take-profit, trailing-stop |
| Infrastructure | Two roles and PostgreSQL | Accounts, external brokers, microservices |

- **UI v0.2 (revision awaiting approval):** `docs/design/mockups/crypto-strategy-lab-v0.2.html`.
- **Tokens:** `docs/design/mockups/design-tokens-v0.2.json`. **Approval:** `docs/design/approvals.md`.
- **Screens:** Realtime, Discovery, Backtest, and News. New libraries do not authorize visual or scope changes.
- Replaceability scenarios do not commit extension features to the MVP.

## Architecture Evidence and Deliverables

- Contract and import-boundary checks demonstrate new strategy/provider implementations
  without engine changes and prevent strategies from importing I/O adapters.
- Golden backtests and stored input snapshots prove simulation and rerun behavior.
- Integration checks cover durable queue concurrency/recovery, reconnect/backfill,
  failure isolation, search bounds, and leaderboard updates.
- A path toward 100,000 candidates requires measured CPU, memory, serialization, queue,
  and database evidence; worker count alone is not a capacity proof.
- README, architecture diagrams, ADRs, demo script, and the UI pack remain
  deliverables. ADRs explain the two roles, durable queue/process pool, explicit registry,
  aggregation, execution assumptions, WebSocket backpressure, and sentiment boundary.
- Local checks run in Ubuntu/Docker; required Actions jobs are `CI / spec`, `CI / lint`,
  `CI / unit`, `CI / integration`, `CI / build`, `CI / web`, and `CI / docs`.

- **Status:** The core MVP (`bootstrap-crypto-strategy-lab`) is implemented and archived, including all seven CI gates, backend domain modules, and the UI v0.2 dashboard (Realtime, Discovery Build & run + Leaderboard, and News). Post-MVP Helm charts and Azure AKS workflow are in progress.
- **Open:** Python/package compatibility, model revision/license/footprint, RSS source, concurrency limits, measured capacity, and Azure deployment.
- **Source audit:** Course references have not been verified against the reference PDF or unavailable `../sources` directory.
