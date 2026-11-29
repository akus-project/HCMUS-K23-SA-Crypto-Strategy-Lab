# Crypto Strategy Lab – Proposal Summary

* **Project Type:** Final Capstone Project (Software Architecture Focus)
* **Core Goal:** Design an extensible, event-driven software architecture to ingest real-time crypto data, combine pluggable trading strategies, run distributed backtests, and rank top-performing strategy combinations.
* **Key Principle:** The primary evaluation criterion is **Software Architecture quality** (modifiability, scalability, decoupling, and reproducibility)—not financial trading profitability.

---

## 1. Problem Context & Objectives

### Problem Statement
* Crypto markets (e.g., `BTC/USDT`) run 24/7 and generate continuous OHLCV (Open, High, Low, Close, Volume) candlestick data.
* Individual technical indicators fail under changing market conditions:
  * **Moving Average (MA):** Performs well in strong trends; fails in sideways/ranging markets.
  * **RSI:** Detects overbought/oversold zones; produces false signals during strong trends.
  * **Support/Resistance (S/R):** Identifies key price zones; depends heavily on detection algorithms.
* **Core Research Question:** *Can we build a system that dynamically plugs in individual strategies, combines them into composite strategies, backtests them, and continuously searches for optimal combinations?*

### 12 System Objectives
1. Ingest historical and real-time market data from Binance.
2. Render real-time candlestick price charts.
3. Monitor up to **4 independent timeframes** simultaneously on one screen.
4. Support hot-pluggable technical analysis strategies.
5. Combine multiple strategies into composite strategies.
6. Backtest strategies against historical candlestick data.
7. Rank strategies using multi-metric performance evaluation.
8. Automatically search for better strategy combinations.
9. Visualize indicators, Buy/Sell signals, and Entry/Exit points on charts.
10. Crawl/collect crypto-related news from external sources.
11. Classify news sentiment using Machine Learning and integrate it as a strategy.
12. Ensure high extensibility so new components can be added without rewriting core modules.

---

## 2. High-Level System Architecture

The proposal recommends an **Event-Driven, Decoupled Architecture** utilizing Adapters, a Plugin Registry, and an asynchronous Queue/Worker pipeline.

```mermaid
flowchart TD
    subgraph External ["External Data Sources"]
        Binance["Binance API & WebSocket"]
        NewsSrc["RSS / News APIs / Web"]
    end

    subgraph Ingestion ["Ingestion & Adapter Layer"]
        MDAdapter["Binance Adapter\n(MarketDataProvider)"]
        NewsProv["News Providers\n(NewsProvider Interface)"]
    end

    subgraph CoreServices ["Core Backend Services"]
        MDService["Market Data Service"]
        NewsService["News Service"]
        SentService["ML Sentiment Service"]
        StratReg["Strategy Registry\n(MA, RSI, BB, SR, Sentiment)"]
    end

    subgraph SearchPipeline ["Continuous Search & Backtest Loop"]
        StratGen["Strategy Generator\n(Random / Domain / Genetic)"]
        JobQueue[("Strategy Job Queue")]
        Workers["Backtest Workers\n(Parallel Simulation)"]
        Evaluator["Evaluator\n(Return, WinRate, MDD, Sharpe)"]
        Ranker["Ranking Service"]
    end

    subgraph Storage ["Persistence"]
        DB[("Database\n(Candles, Versions, Experiments, Trades, News)")]
    end

    subgraph Client ["Frontend Dashboard"]
        UI["4-Chart Workspace + Leaderboard + Trade Detail"]
    end

    Binance --> MDAdapter --> MDService
    NewsSrc --> NewsProv --> NewsService --> SentService
    SentService --> DB
    SentService -.->|Feeds Context| StratReg

    MDService <-->|REST / WebSocket| UI
    MDService --> DB

    StratReg --> StratGen
    StratGen --> JobQueue --> Workers --> Evaluator --> Ranker
    Ranker --> DB
    Ranker -.->|LeaderboardUpdated Event| UI
    Ranker -.->|Feedback Loop| StratGen
```

---

## 3. Core Functional Modules (Modules 1–11)

| Module | Name | Key Responsibilities & Architectural Rules |
| :--- | :--- | :--- |
| **Module 1** | **Realtime Market Data** | • Fetches **Historical Data** (backtesting, indicators, ML) and **Realtime Data** (live ticks).<br>• Uses `MarketDataAdapter` interface so adding `OKXAdapter` or `BybitAdapter` requires zero frontend changes.<br>• Pushes updates via WebSocket (no HTTP polling). |
| **Module 2** | **Multi-Timeframe Chart** | • Displays up to **4 charts** simultaneously (e.g., `5m`, `15m`, `1h`, `4h`).<br>• Changing one chart's timeframe reloads only that chart.<br>• Visualizes Candlesticks, Volume, MA, Bollinger Bands, S/R zones, Buy/Sell signals, Entry, Stop Loss, and Take Profit. |
| **Module 3** | **Strategy Engine** | • Standardized interface: `Strategy.analyze(context)` -> BUY | SELL | HOLD`.<br>• `context` provides price, volume, candles, timeframe, indicators, and sentiment.<br>• **Strict Separation:** Strategies contain *only* trading logic (no API calls, DB queries, or UI code). |
| **Module 4** | **Strategy Plugin** | • Supports adding new strategies (e.g., `MACD`, `SMC`, `Wyckoff`) via `StrategyRegistry.register(...)`.<br>• Eliminates `if/else` chains using Strategy, Factory, Registry, and Dependency Injection patterns. |
| **Module 5** | **Composite Strategy** | • Combines multiple child strategies into one composite signal.<br>• **Majority Vote:** Counts `BUY` vs. `SELL` vs. `HOLD` votes.<br>• **Weighted Combination:** Encodes signals ($BUY = +1, HOLD = 0, SELL = -1$) and computes weighted sum:<br>$\text{Score} = \sum (w_i \times \text{Signal}_i)$ (e.g., $\text{Score} > 0.3 \rightarrow BUY$, $\text{Score} < -0.3 \rightarrow SELL$). |
| **Module 6** | **Strategy Search Engine** | • Explores strategy combinations and parameter spaces.<br>• **Random Search:** Samples random combinations.<br>• **Domain-Guided Search:** Picks 1 Trend (`MA`/`MACD`) + 1 Momentum (`RSI`) + 1 Structure (`S/R`/`SMC`).<br>• **Advanced (Optional):** Genetic Algorithms, Bayesian Optimization, RL, LLM-generated strategies. |
| **Module 7** | **Backtesting Engine** | • Replays historical candles to simulate trades (`Entry`, `Exit`, `PnL`).<br>• Computes metrics beyond raw profit: **Total Return, Win Rate, Trade Count, Max Drawdown (MDD), Profit Factor, Sharpe Ratio**. |
| **Module 8** | **Leaderboard** | • Displays **Top-K** (e.g., Top 10) strategies sorted by Return, Win Rate, MDD, Sharpe, or composite score:<br>$\text{Overall Score} = 0.5 \times \text{Return} + 0.2 \times \text{WinRate} + 0.3 \times \text{RiskScore}$. |
| **Module 9** | **Continuous Strategy Loop** | • Executes background optimization: `Generate -> Queue -> Backtest -> Evaluate -> Rank -> Repeat`.<br>• Enforces **Stop Conditions** (e.g., max 100 candidates, 1-hour limit, or 50 iterations with no improvement) and supports Pause/Resume. |
| **Module 10** | **News Crawler** | • Collects articles via `NewsProvider` interface (RSS, News APIs, Web Crawlers).<br>• Normalizes output into a unified `NewsItem` schema (`id`, `title`, `content`, `source`, `publishedAt`, `relatedCoins`, `url`). |
| **Module 11** | **Sentiment Analysis** | • ML model classifies news into `POSITIVE`, `NEGATIVE`, or `NEUTRAL` with a score.<br>• Plugs back into the Strategy Engine as a `NewsSentimentStrategy` (e.g., 1h avg sentiment $> 0.7 \rightarrow BUY$). |

---

## 4. End-to-End Execution & Event Flows

### Continuous Search & Real-Time UI Update Sequence

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as Frontend Dashboard
    participant Gen as Strategy Generator
    participant Queue as Job Queue
    participant Worker as Backtest Worker
    participant Eval as Evaluator & Ranker
    participant DB as Database

    User->>UI: Click "START SEARCH" (BTCUSDT, 5m)
    UI->>Gen: Start Loop (Stop Condition: 100 runs)
    loop Until Stop Condition Met
        Gen->>Queue: Enqueue Candidate (MA20 + RSI14 + SR)
        Queue->>Worker: Dispatch Job
        Worker->>DB: Fetch Historical Candles
        Worker->>Worker: Simulate Trades (82 trades)
        Worker-->>Eval: Publish BacktestCompletedEvent
        Eval->>Eval: Compute Return, WinRate, MDD, Score
        Eval->>DB: Save Experiment & Versioned Strategy
        alt New Score > Top-10 Threshold
            Eval-->>UI: Push LEADERBOARD_UPDATED (WebSocket)
            UI->>UI: Auto-refresh Top-K Table
        end
    end
```

### Domain Events (Event-Driven Decoupling)
* **Market Events:** `MarketPriceUpdated`, `CandleClosed`
* **Search & Backtest Events:** `StrategyGenerated`, `BacktestStarted`, `BacktestCompleted`
* **Ranking Events:** `StrategyEvaluated`, `LeaderboardUpdated`
* **News & ML Events:** `NewsCollected`, `SentimentAnalyzed`

---

## 5. Database Entities & Reproducibility

To guarantee **Reproducibility** (Section 36), strategy parameters are never overwritten; updates create a new version (`v1` $\rightarrow$ `v2`).

| Entity / Table | Key Fields | Architectural Purpose |
| :--- | :--- | :--- |
| **Candles** | `pair`, `timeframe`, `timestamp`, `open`, `high`, `low`, `close`, `volume` | Stores historical OHLCV market data for backtesting and chart rendering. |
| **StrategyDefinition** | `id`, `name`, `parameters`, `version`, `createdAt` | Immutable record of strategy logic and hyperparameters (`v1`, `v2`, etc.). |
| **Experiment** | `id`, `combination`, `strategyVersionId`, `dataset`, `timeframe`, `metrics` | Links every backtest result to the exact strategy version and historical dataset used. |
| **Trades** | `id`, `experimentId`, `entryTime`, `entryPrice`, `exitTime`, `exitPrice`, `profit` | Granular trade log enabling click-to-highlight Entry/Exit visualization on charts. |
| **News** | `id`, `title`, `content`, `source`, `publishedAt`, `relatedCoin`, `sentiment`, `score` | Stores normalized articles and ML sentiment outputs for `NewsSentimentStrategy`. |
| **Leaderboard** | `rank`, `experimentId`, `overallScore` | Tracks Top-K strategies (either materialized or queried from `Experiment`). |

---

## 6. Architectural Quality Drivers & Anti-Patterns

### Architectural Drivers (Section 32)
* **Modifiability:** Add `MACDStrategy` by implementing 1 class and registering it—zero edits to core engine or UI.
* **Scalability:** Scale from 10 to 100,000 backtests by adding parallel workers consuming from the Job Queue.
* **Realtime Latency:** Stream Binance WebSocket ticks directly through backend adapters to frontend WebSockets.
* **Reliability:** Handle Binance WebSocket disconnections via automatic reconnect, retry, and candle gap recovery.
* **Maintainability:** Swap `RandomSearch` for `GeneticSearch` via `StrategyGenerator` interface without altering the Backtester.
* **Observability:** Track loop status (running/paused), candidates tested, execution latency, failed jobs, and current Top-1 strategy.

### Anti-Patterns to Avoid (Section 44)
* **God Service:** A single `TradingService` handling Binance API, RSI math, news crawling, ML inference, backtesting, DB writes, and WebSockets.
* **Hard-Coded Combinations:** Writing `if (MA && RSI) ... else if (MA && BB)` instead of using a `CompositeStrategy` engine.
* **Business Logic in Frontend:** Calculating indicators, backtests, or rankings inside React/Vue components.
* **Direct DB Access in Strategies:** Allowing `RSIStrategy` to query MySQL/PostgreSQL directly instead of receiving a `Context` object.
* **Coupled Crawler & ML:** Embedding BERT model inference directly inside the web crawler loop.

---

## 7. MVP Scope vs. Extensions & Deliverables

### MVP Requirements vs. Optional Extensions

| Area | Minimum Viable Product (MVP) | Optional Extensions |
| :--- | :--- | :--- |
| **Market Data & UI** | Binance data, realtime candlestick chart, up to **4 timeframes**. | Multiple coins, multiple exchanges (`OKX`, `Bybit`). |
| **Strategies** | At least **4 strategies** (`MA`, `RSI`, `Bollinger`, `S/R`) + Composite engine. | `MACD`, `SMC`, `Wyckoff`, Stop Loss / Take Profit / Trailing Stop. |
| **Search & Backtest** | Historical simulation, Return/WinRate/MDD/Trades metrics, **Random Search**. | Domain-Guided Search, Genetic Algorithm, Bayesian Optimization, LLM Search. |
| **News & ML** | Basic pipeline: Collect $\rightarrow$ Store $\rightarrow$ Sentiment Analysis. | `NewsSentimentStrategy` integrated into composite search loop. |
| **Infrastructure** | Clean modular architecture with Queue/Worker simulation. | Redis, Kafka/RabbitMQ, Microservices, CQRS / Event Sourcing. |

### Required Deliverables & Defense Scenarios (Sections 40–46)
* **Artifacts:** Complete Source Code Repository, `README.md`, Architecture Document (Context, Containers, Component Responsibilities, Data/Realtime/Search Flows), and **Architectural Decision Records (ADRs)** (e.g., *ADR-001: Why WebSocket?*, *ADR-002: Why Plugin Architecture?*, *ADR-003: Why Queue for Backtesting?*, *ADR-004: Why Separate Sentiment Service?*).
* **Live Evaluation Scenarios:**
  1. Live-add `MACDStrategy` to prove minimal code impact.
  2. Swap `RandomGenerator` with `DomainGuidedGenerator` without touching the Backtester.
  3. Demonstrate fault isolation (e.g., News Service goes down while real-time charts continue running).
  4. Trace a Top-1 Leaderboard entry back to its exact `StrategyDefinition` version and highlight its trades on the chart.