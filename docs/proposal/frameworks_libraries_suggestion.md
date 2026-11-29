# Crypto Strategy Lab: Frameworks & Third-Party Libraries Report

**Target System:** Crypto Strategy Lab (Capstone Architecture)

**Design Philosophy:** Minimum Setup Friction, Zero Over-Engineering, 100% Feature Coverage & Clean Architectural Boundaries

## Executive Summary

As emphasized in Sections 37–39 of the project specification, **Crypto Strategy Lab** is evaluated on **software architecture quality** (modifiability, decoupling, concurrency, and reproducibility) rather than enterprise infrastructure scale. Adding heavy distributed brokers, multiple backend languages, or compiled C binaries creates unnecessary setup friction without improving the architectural demonstration.

This report defines a **lean, minimum-effort stack** that fulfills every functional module and architectural scenario in the proposal using lightweight, well-supported libraries.

> **Core Architectural Strategy (Unified Single-Backend Stack):**
>
> Use **Next.js (or Vite + React) + shadcn/ui + TradingView Lightweight Charts** on the frontend, paired with a **single Python (FastAPI)** backend backed by **PostgreSQL**. Concurrency for real-time Binance streaming, parallel backtesting workers, and event-driven updates is handled natively using Python's `asyncio.Queue`, `ProcessPoolExecutor`, and an in-memory `EventBus`—eliminating the need for separate Node.js services, Redis, Kafka, or TimescaleDB extensions.

---

## 1. Frontend Frameworks & UI Libraries

**Module 2 (Multi-Timeframe Chart)**, **Module 8 (Leaderboard)**, and **Section 26 (Trade Detail)** require rendering up to four independent candlestick panels simultaneously (`5m`, `15m`, `1h`, `4h`), switching timeframes without reloading the page, visualizing strategy overlays and trade markers, and displaying live-updating rankings.

| Layer / Capability | Selected Library | Role & Why It Minimizes Effort |
| :--- | :--- | :--- |
| **Frontend Framework** | **Next.js (React + TypeScript)** *(or Vite + React)* | Provides clean component isolation so each of the 4 chart slots manages its own state and WebSocket subscription independently without full-page reloads. |
| **UI Component System** | **shadcn/ui + Tailwind CSS + Lucide Icons** | Copy-paste accessible components (Cards, Tabs, Badges, Switches, Dialogs, Data Tables) for timeframe selectors, strategy plugin toggles, search loop controls (Start/Pause/Stop), and the Top-K Leaderboard—with zero runtime bloat. |
| **Charts, Indicators & Signals** | **TradingView Lightweight Charts** (`lightweight-charts`) | A single ~45 KB HTML5 Canvas library that handles candlesticks, volume histograms, Moving Average / Bollinger Band line series, Support/Resistance horizontal price lines, and Buy/Sell/Entry/Exit markers at 60 FPS. |
| **Client State & Data Fetching** | **React Hooks / Zustand** | Lightweight state store tracking active symbols, per-chart timeframes, selected composite strategies, and incoming WebSocket tick/leaderboard events. |

*What was removed to avoid over-engineering:* **Apache ECharts**, **TanStack Table**, and **Redux Toolkit** were removed because `lightweight-charts` already covers all chart overlays, and standard React tables styled with **shadcn/ui** `<Table>` components cleanly render the Top-10 Leaderboard and Trade Detail lists.

---

## 2. Backend Framework & In-Process Concurrency

Sections 24, 31, and 34 require avoiding a monolithic *"God Service"* by separating Market Data ingestion, Strategy Generation, Backtest Workers, Evaluation, Ranking, and News/Sentiment pipelines using event-driven communication.

### 2.1 Web API & Real-Time WebSocket Server
* **Python + FastAPI (`uvicorn`):** Serves REST endpoints (historical candles, experiment results, strategy registration) and native WebSocket endpoints (`/ws`) in one codebase. Because FastAPI is built on `asyncio`, it streams real-time price ticks (`MarketPriceUpdated`) and leaderboard changes (`LeaderboardUpdated`) to the frontend with minimal boilerplate.

### 2.2 Asynchronous Queue, Parallel Workers & Event Bus
* **`asyncio.Queue` + `concurrent.futures.ProcessPoolExecutor`:** Directly satisfies *ADR-003 (Queue for Backtesting)* and Section 43 (Parallel Workers). The Strategy Search Engine pushes candidate combinations into an async queue; a pool of worker processes executes CPU-bound backtests in parallel across CPU cores while supporting pause, resume, progress tracking, and stop conditions—with zero external broker setup.
* **Lightweight In-Memory `EventBus` (~25 lines of Python):** Implements the Publish/Subscribe pattern for internal domain events (`CandleClosed`, `StrategyGenerated`, `StrategyEvaluated`, `LeaderboardUpdated`). Backtest workers emit `StrategyEvaluated` without knowing anything about the Ranking Service or WebSocket layer.

*What was removed to avoid over-engineering:* **NestJS**, **Redis**, **BullMQ**, **Celery**, **Kafka**, and **RabbitMQ** were removed. Maintaining two backend languages (TypeScript + Python) doubles data serialization overhead, while Python's built-in concurrency primitives cleanly prove the Queue + Worker + Event architecture out of the box.

---

## 3. Market Data Adapters & Technical Indicator Libraries

**Module 1 (Realtime Market Data)** requires fetching historical OHLCV candles and streaming real-time prices from Binance behind an exchange-agnostic **Market Data Adapter** interface with automatic reconnection.

| Category | Selected Library | Role & Why It Minimizes Effort |
| :--- | :--- | :--- |
| **Binance REST & WebSocket** | **`httpx` + `websockets`** *(or **`ccxt`**)* | Wrapped inside a `BinanceAdapter` implementing an abstract `MarketDataProvider` interface. `httpx` fetches historical `/api/v3/klines`, while `websockets` maintains auto-reconnecting `<symbol>@kline_<interval>` streams normalized into internal `Candle` objects. |
| **Technical Indicators** | **`pandas` + `pandas-ta`** | Installs cleanly via `pip install pandas-ta` with zero C compiler dependencies. Computes SMA/EMA (MA), RSI, Bollinger Bands, MACD, and ATR on OHLCV DataFrames in a single line of code. |
| **Support / Resistance & SMC** | **`scipy.signal`** (`argrelextrema`) or pure `pandas` rolling min/max | Detects local swing highs and lows algorithmically to generate Support and Resistance price zones without heavy external dependencies. |

*What was removed to avoid over-engineering:* **TA-Lib** was replaced by **`pandas-ta`** because `TA-Lib` requires compiling underlying C system libraries that frequently fail across Windows, macOS, and Docker environments.

---

## 4. Strategy Engine, Backtesting & Search Libraries

**Modules 3, 4, 5, 6, 7, and 9** form the architectural core of the project: hot-pluggable strategies, Majority Vote / Weighted Combination, historical trade simulation, multi-metric evaluation, and automated search loops.

* **Custom Object-Oriented Strategy & Backtest Engine (Pure Python, ~80–120 lines):**
  * Third-party backtesting frameworks (`Backtrader`, `VectorBT`) force strategies into rigid library-specific DSLs, which obscures the exact design patterns your proposal is graded on.
  * Writing a clean, custom engine in pure Python directly showcases:
    1. **Strategy Pattern & Plugin Registry:** `BaseStrategy.analyze(context) -> Signal (BUY | SELL | HOLD)` registered via `StrategyRegistry.register("MACD", MACDStrategy)`.
    2. **Composite Pattern:** `CompositeStrategy` wrapping multiple child strategies using configurable **Majority Vote** or **Weighted Score** rules.
    3. **Decoupled Backtester & Evaluator:** Iterates over historical candles to simulate `Entry` and `Exit` trades, returning structured `Trade` logs plus `Total Return`, `Win Rate`, `Max Drawdown`, `Profit Factor`, and `Sharpe Ratio`.
* **Search Algorithms (Pure Python + Optional `optuna`):**
  * **Random Search & Domain-Guided Search (MVP):** Easily implemented in ~40 lines of Python by sampling 1 Trend (`MA`/`MACD`) + 1 Momentum (`RSI`) + 1 Structure (`SupportResistance`) strategy per candidate.
  * **`optuna` (Optional Extension):** If demonstrating Section 18 (Bayesian / Evolutionary Search), `optuna` plugs directly into the `StrategyGenerator` interface without altering the Backtester or Evaluator.

---

## 5. News Crawler & ML Sentiment Analysis

**Modules 10 and 11** require collecting crypto news via an extensible `NewsProvider` interface, classifying sentiment with Machine Learning, and exposing sentiment as a pluggable `NewsSentimentStrategy`.

| Pipeline Stage | Selected Library | Role & Why It Minimizes Effort |
| :--- | :--- | :--- |
| **News Collection** | **`feedparser` + `httpx`** | Fetches and parses crypto RSS feeds (CoinDesk, Cointelegraph, Decrypt) into normalized `NewsItem` objects (`title`, `content`, `source`, `publishedAt`, `relatedCoins`) behind a `NewsProvider` interface. |
| **ML Sentiment Classification** | **Hugging Face `transformers`** (`ProsusAI/finbert`) | Runs pre-trained financial sentiment classification in ~5 lines of Python, outputting `POSITIVE`, `NEGATIVE`, or `NEUTRAL` along with a confidence score (`-1.0` to `+1.0`). |

*What was removed to avoid over-engineering:* **Crawlee** and **ONNX Runtime** optimization pipelines were removed. RSS feeds via `feedparser` provide clean, structured headlines without HTML scraping fragility, and `ProsusAI/finbert` runs fast enough on standard CPUs for periodic news batches.

---

## 6. Database & Experiment Reproducibility

Sections 35 and 36 require storing historical candles, immutable versioned strategy definitions (`v1`, `v2`), experiment metadata, simulated trade logs, and analyzed news.

* **PostgreSQL + `SQLAlchemy` (or `SQLModel`):**
  * A single relational database handles every persistence requirement cleanly:
    * `candles`: Indexed on `(pair, timeframe, timestamp)` for fast historical range queries.
    * `strategy_definitions`: Stores `name`, `version`, and `parameters_json` (`JSONB`) so editing parameters creates `v2` rather than overwriting `v1`.
    * `experiments` & `trades`: Links every Leaderboard score to its exact `strategy_definition_id`, dataset range, and entry/exit trade list for full reproducibility.
    * `news_items`: Stores collected articles alongside their ML `sentiment` label and `score`.

*What was removed to avoid over-engineering:* **TimescaleDB** and **Redis `ZSET`** were removed. Standard PostgreSQL B-tree indexes handle hundreds of thousands of candles effortlessly, and `SELECT * FROM experiments ORDER BY overall_score DESC LIMIT 10` computes the Top-K Leaderboard in milliseconds.

---

## 7. Complete Dependency Checklist

Your entire project can be built and demonstrated using only these dependencies:

### Frontend (`package.json`)
* `next` (or `vite` + `react` + `react-dom`)
* `typescript`
* `tailwindcss`
* `shadcn/ui` (Radix UI primitives + `class-variance-authority` + `clsx` + `tailwind-merge`)
* `lucide-react`
* `lightweight-charts`

### Backend (`requirements.txt`)
* `fastapi`
* `uvicorn[standard]`
* `websockets`
* `httpx`
* `pandas`
* `pandas-ta`
* `scipy`
* `sqlalchemy` + `psycopg2-binary`
* `feedparser`
* `transformers` + `torch`

---

## 8. Architectural Verification Matrix

| Proposal Scenario (Sections 40–45) | Minimalist Architectural Solution |
| :--- | :--- |
| **Add a new Strategy (`MACDStrategy`)** | Create one class inheriting `BaseStrategy` and call `StrategyRegistry.register(...)`. Zero edits to Backtester, Queue, or Next.js/shadcn UI. |
| **Swap Search Algorithm (`Random` → `DomainGuided`)** | Implement `StrategyGenerator` interface; downstream `asyncio.Queue` and `BacktestWorker` remain untouched. |
| **Add Exchange (`Binance` → `OKX`)** | Implement `MarketDataProvider` adapter outputting normalized `Candle` objects; frontend WebSocket contract stays identical. |
| **Scale from 100 to 100,000 Backtests** | Increase `max_workers` in `ProcessPoolExecutor` (or swap `asyncio.Queue` for a distributed broker later without changing worker logic). |
| **News/ML Service Failure Isolation** | News polling runs as an independent background task; if it fails, live charts and technical backtests continue uninterrupted. |
| **Leaderboard Reproducibility** | Every `Experiment` row references an immutable `StrategyDefinition` `(id, version, parameters_json)` in PostgreSQL. |