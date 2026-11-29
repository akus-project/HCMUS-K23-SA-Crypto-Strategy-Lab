# Crypto Strategy Lab: Frameworks and Libraries

Reviewed decision: the owner approved Python/FastAPI and the documentation revisions
on 2026-11-29. This report summarizes the selected implementation stack. Observable
requirements live in `openspec/changes/bootstrap-crypto-strategy-lab/specs/`; the
architecture, dependency inventory, and trade-offs live in that change's `design.md`.

## Selected Stack

| Area | Selection | Boundary and purpose |
|---|---|---|
| Frontend | React, TypeScript, Vite | Thin client for charts, controls, tables, and live status |
| UI | Tailwind CSS, selected shadcn/ui components, Lucide icons | Implement approved tokens and components; no new layout approval is implied |
| Charts | TradingView Lightweight Charts | Candles, volume, indicator series, custom overlays, and trade markers |
| View state | React hooks | Per-chart context and shared selection; one WebSocket with topic subscriptions |
| API | FastAPI and Uvicorn | REST, WebSocket, validation, and lifecycle wiring |
| Market adapters | HTTPX and websockets | Binance REST/backfill and live kline transport behind MarketDataProvider |
| Indicators | pandas and pandas-ta | Calculations behind a backend indicator boundary |
| Support/resistance | Rolling min/max | Avoid an additional SciPy dependency for the MVP |
| Strategy/backtest/search | Custom Python modules | Explicit Strategy/Composite/Registry patterns, next-candle execution, separate evaluator |
| Persistence | PostgreSQL, SQLAlchemy, psycopg | Immutable definitions, candles, experiments, trades, durable jobs, news, and sentiment |
| Migrations | Alembic | Versioned database changes |
| News | HTTPX and feedparser | One English RSS provider behind NewsProvider |
| Sentiment | Transformers, PyTorch, ProsusAI/finbert | Pretrained financial classification behind SentimentAnalyzer |
| Observability | Python logging and prometheus-client | Structured correlation IDs, queue/ingestion/model metrics, health/readiness |
| Verification | pytest, pytest-asyncio, Ruff, mypy, Import Linter | Behavior, async flows, typing, lint, and module boundaries |

These are planned dependencies, not installed or pinned manifests. shadcn/ui copies
component source and brings component-specific primitives/helpers; record the actual
imports and direct dependencies when scaffolded. The approved UI source remains
`docs/design/mockups/crypto-strategy-lab.html`, with tokens and approval recorded under
`docs/design/`. Library choice does not authorize changing that UI.

## Runtime and Durable Work

Use one Python backend package and image with two roles:

- **api:** FastAPI/Uvicorn, one Binance ingester, REST, WebSocket fan-out, and live charts.
- **worker:** durable search/backtest/news orchestration, a bounded ProcessPoolExecutor
  for CPU-heavy backtests, and separately bounded sentiment execution capacity.

PostgreSQL jobs use SKIP LOCKED, leases, retries, and idempotent completion. An
asyncio.Queue can provide bounded local buffering; it is not durable, is not a
cross-process transport, and cannot alone provide restart recovery. Persist candidates,
seed state, progress, and stop-condition state before claiming resumability. Pause stops
new candidate submissions and retains completed results; reclaim expired leases after
worker loss. Limit executor submissions as well as process counts.

Pass picklable domain inputs/results across the process boundary, never sessions,
sockets, or an in-memory event bus. The parent commits results and then publishes events.
Use an in-process dispatcher locally and PostgreSQL LISTEN/NOTIFY for UI-visible changes
between roles. Notifications are hints: reconnecting clients refetch stored state.

Async I/O does not make CPU-heavy computation nonblocking. Database operations use
psycopg async connections through SQLAlchemy; concurrent tasks own separate sessions.
Blocking parsing or model inference must not run on the API event loop.

## Strategy, Backtest, and Search Scope

Strategies are pure `analyze(context) -> BUY | SELL | HOLD` implementations. Register
factories explicitly at startup. Adding code requires deployment/restart; runtime
hot-loading is not promised. Definitions and parameter versions are immutable.

The MVP includes MA, RSI, Bollinger Bands, support/resistance, composite majority and
weighted policies, and the sentiment strategy. The custom engine implements single
long/short positions, next-candle-open execution, reversals, fees/slippage, final close,
and a separate evaluator. Do not estimate implementation effort from a fixed line count.
Indicators must not read future candles.

Random search is the only MVP search method. Domain-guided search, MACD, SMC/Wyckoff,
Genetic/Bayesian/LLM search, Optuna, and stop-loss/take-profit/trailing-stop are extensions.
Registration and generator contract tests demonstrate replaceability without adding
those production features.

## Sentiment Mapping and Reproducibility

FinBERT returns probabilities for positive, negative, and neutral labels. Map labels by
name. Confidence is a value in [0,1]; it is not a signed sentiment score. The adapter
uses `P(positive) - P(negative)` for direction, with zero for a neutral classification.
Record the pinned model/tokenizer revision and score-mapping version. Keep the existing
signed-score contract in [-1,1] and the missing-input-to-HOLD strategy behavior.

Fetch and package model artifacts before the demo, not during article requests. There
is no runtime or project-specific offline model training. A failed model leaves an
article stored without sentiment and does not fabricate a neutral result. Use published
time for snapshots and store source news/model versions for traceability.

Experiments retain dataset hashes, immutable strategy versions, parameters, range,
fees, slippage, seed, engine version, and code revision. A strategy version alone does
not make an experiment reproducible.

## Alternatives and Limits

- Next.js and Zustand remain unselected alternatives; Vite and hooks fit the current UI.
- SQLModel, ccxt, SciPy, and Optuna are not selected. One Binance adapter and simple
  support/resistance do not require them.
- Backtrader and VectorBT are alternatives, not inherently unsuitable frameworks. The
  custom engine is chosen to expose this project's narrow execution rules and boundaries.
- Redis, Celery, Kafka/RabbitMQ, and TimescaleDB are unnecessary for the current scope;
  PostgreSQL supplies storage and durable jobs. This is a design choice, not a throughput proof.
- Do not promise compiler-free installation, fixed bundle size, 60 FPS, millisecond
  rankings, CPU model throughput, or 100,000-candidate capacity without measurements.
- Verify compatible Python, pandas-ta, PyTorch, and other package versions and Linux
  wheels together. Review model/package licensing and chart attribution before packaging.

## Verification and Open Decisions

Run appropriate checks locally in Ubuntu/Docker. Planned required Actions jobs are
`CI / spec`, `CI / lint`, `CI / unit`, `CI / integration`, `CI / build`, `CI / web`, and
`CI / docs`. No workflow exists yet; a task stays unchecked until its required run passes
and the URL is recorded. Tests cover contracts, golden backtests, deterministic seeds,
queue retries/recovery, reconnect/backfill, failure isolation, and UI states.

The 100,000-candidate scenario requires measured CPU, memory, serialization, database,
and queue evidence; increasing max_workers alone is insufficient. Initial RSS feed,
pinned model revision, package versions, concurrency bounds, capacity, and exact Azure
deployment remain to be verified. The source section numbering in the original findings
has not been audited against the reference PDF or the unavailable `../sources` directory.

## Primary References

- [FastAPI concurrency](https://fastapi.tiangolo.com/async/)
- [Python asyncio queues](https://docs.python.org/3/library/asyncio-queue.html)
- [Python process executors](https://docs.python.org/3/library/concurrent.futures.html)
- [SQLAlchemy asyncio](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [FinBERT model card](https://huggingface.co/ProsusAI/finbert)
- [pandas-ta package metadata](https://pypi.org/project/pandas-ta/)
- [Lightweight Charts documentation](https://tradingview.github.io/lightweight-charts/docs)
