# Crypto Strategy Lab: Frameworks and Libraries

This inventory explains planned technology choices and where they belong; it is not an installed dependency list.

- **Decision:** Python/FastAPI approved on 2026-11-29.
- **Requirements:** `openspec/specs/`.
- **Architecture and trade-offs:** the change’s `design.md`.

This runtime view places the proposed libraries in the browser, API, worker, and storage roles. Package versions remain unverified.

![Proposed logical view diagram](../artifacts/archify/structure/logical-view.png)

[Editable Archify source](../artifacts/archify/structure/logical-view.json) | [Interactive view](../artifacts/archify/structure/logical-view.html)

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

- Frontend UI dependencies (`tailwindcss`, `@tailwindcss/vite`, `lucide-react`, `clsx`, `tailwind-merge`, `class-variance-authority`) are installed and pinned in `web/package.json`; copied shadcn/ui primitives live under `web/src/components/ui/` (`badge`, `button`, `card`, `input`, `select`, `separator`, `table`).
- Visual design system: `docs/design/coinbase-design.md` (with Light/Dark mode tokens) layered onto the `docs/design/mockups/crypto-strategy-lab-v0.2.html` workspace structure; approvals are recorded in `docs/design/approvals.md`.

## Runtime and Durable Work

Use one Python backend package and image with two roles:

- **api:** FastAPI/Uvicorn, one Binance ingester, REST, WebSocket fan-out, and live charts.
- **worker:** durable search/backtest/news orchestration, a bounded ProcessPoolExecutor
  for CPU-heavy backtests, and separately bounded sentiment execution capacity.

- PostgreSQL jobs use `SKIP LOCKED`, leases, retries, and idempotent completion.
- Persist candidates, seed state, progress, and stop conditions for recovery; reclaim expired leases.
- Pause stops new submissions and retains completed results. Limit submitted work and process counts.
- `asyncio.Queue` may buffer local work; it does not provide durability or cross-process transport.
- Pass picklable domain inputs and results to processes; keep sessions, sockets, and event buses in their owning process.
- Commit results before publishing. PostgreSQL `LISTEN/NOTIFY` provides hints; reconnecting clients refetch stored state.
- Use async psycopg via SQLAlchemy, with a separate session per concurrent task.
- Run blocking parsing and model inference outside the API event loop.

## Strategy, Backtest, and Search Scope

- **Contract:** Pure `analyze(context) -> BUY | SELL | HOLD`; register factories at startup.
- **Versions:** Definitions and parameters are immutable. New strategy code needs deployment and restart.
- **MVP:** MA, RSI, Bollinger Bands, support/resistance, sentiment, and majority/weighted composites.
- **Backtests:** One long/short position, next-candle execution, reversal, fees, slippage, final close, and separate evaluation.
- **Data:** Indicators must not use future candles.
- **Search:** Seeded random search only; registration and generator contract tests demonstrate replaceability.
- **Extensions:** Domain-guided, genetic, Bayesian, and LLM search; MACD, SMC/Wyckoff, Optuna, and stop-loss/take-profit/trailing-stop.

## Sentiment Mapping and Reproducibility

- Map FinBERT positive, negative, and neutral probabilities by label.
- Keep confidence in [0,1] separate from the signed score in [-1,1].
- Derive direction with `P(positive) - P(negative)`; return zero for a neutral classification.
- Record model/tokenizer revision and score-mapping version; missing strategy inputs yield HOLD.
- Package model artifacts before the demo. No runtime or project-specific offline training is planned.
- On model failure, retain the article without a sentiment result; do not fabricate neutral sentiment.
- Build snapshots using published time and preserve news/model versions.
- Record experiment dataset hash and range, strategy version and parameters, fees, slippage, seed, engine version, and code revision.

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

- **Local:** Run appropriate checks in Ubuntu/Docker.
- **Actions:** `CI / spec`, `CI / lint`, `CI / unit`, `CI / integration`, `CI / build`, `CI / web`, and `CI / docs` are implemented in `.github/workflows/ci.yml`; all seven passed in [run 46566897072](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/46566897072).
- **Status:** The scaffold and CI gates are verified. Business-feature work still requires capability-specific tests and passing Actions checks.
- **Coverage:** Contracts, golden backtests, deterministic seeds, queue recovery, reconnect/backfill, failure isolation, and UI states.
- **Capacity:** Evaluate CPU, memory, serialization, database, and queue behavior before claiming support for 100,000 candidates.
- **Open:** RSS feed, model revision and license, package compatibility, concurrency bounds, measured capacity, and Azure deployment.
- **Source audit:** Original section references have not been checked against the reference PDF or unavailable `../sources` directory.

## Primary References

- [FastAPI concurrency](https://fastapi.tiangolo.com/async/)
- [Python asyncio queues](https://docs.python.org/3/library/asyncio-queue.html)
- [Python process executors](https://docs.python.org/3/library/concurrent.futures.html)
- [SQLAlchemy asyncio](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [FinBERT model card](https://huggingface.co/ProsusAI/finbert)
- [pandas-ta package metadata](https://pypi.org/project/pandas-ta/)
- [Lightweight Charts documentation](https://tradingview.github.io/lightweight-charts/docs)
