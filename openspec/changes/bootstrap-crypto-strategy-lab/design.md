# Design

## Context

This is a greenfield repository: it contains OpenSpec planning structure and repository
conventions, but no application code, tests, migrations, or frontend. The proposal defines
the motivation and scope; the delta specs define observable behavior. This document
defines how the system is structured to satisfy those specs.

Fixed constraints from the decision phase:

- Go, with a team of 2-3 people who are fluent in Go
- 4-6 weeks to the final demo
- Docker Compose with Postgres; single-user dashboard
- Live Binance data for the demo
- GitHub Actions is the only verification environment; no local test runs

## Goals / Non-Goals

**Goals:**

- Enforce replaceable boundaries for strategies, market providers, search methods, news
  providers, and sentiment analyzers.
- Prove the architecture with executable checks, not only diagrams.
- Keep the realtime path fast and independent from the batch backtest path.
- Make every leaderboard result reproducible from stored inputs.
- Keep the frontend a thin view with no trading, backtest, or ranking logic.

**Non-Goals:**

- Microservices, Kafka, or Redis
- Real-money order execution or exchange credentials
- Authentication, accounts, or roles
- Additional exchanges or symbols beyond BTCUSDT and ETHUSDT
- Runtime loading of `.so` plugins
- Funding, liquidation, margin, or leverage modeling
- Stop loss, take profit, trailing stop, or position sizing
- Domain-guided, genetic, Bayesian, or LLM-based search
- Runtime training of sentiment models
- Mobile client

## Architectural Drivers

| Driver | Mechanism |
|---|---|
| Modifiability | Consumer-defined ports, compile-time strategy registry, versioned definitions, `depguard` boundaries |
| Scalability | Stateless workers, Postgres job queue, precomputed indicator cache, partitionable jobs |
| Realtime | `api` owns ingestion, in-process hub, WebSocket fan-out, slow-client conflation |
| Reliability | Reconnect with backoff, gap backfill, idempotent upserts, job retries, bulkheads |
| Performance | One indicator computation per dataset/parameter set, bounded worker pool, indexed queries |
| Maintainability | Bounded contexts, pure domain, contract and golden tests, no ORM or hidden framework |
| Observability | Structured logs, Prometheus metrics, health/readiness, search progress events |

## Evaluation Scenarios

| Grading scenario | How the design answers it | Evidence |
|---|---|---|
| Add a MACD strategy | New plugin package plus registry call; engine untouched | Test-only strategy registration and contract tests |
| Add OKX beside Binance | New market-provider adapter; frontend and strategies unchanged | Replay adapter proves the port; ADR for provider boundary |
| Replace Random with domain-guided search | New generator behind the same candidate contract; backtester unchanged | Generator interface and ADR |
| Grow from 100 to 100,000 candidates | Add workers and partition jobs; reuse indicator cache and read model | Queue/worker design and scaling note |
| News service fails | News pipeline is isolated in the worker; chart and backtest paths continue | Failure-isolation spec and integration test |
| Sentiment model changes | New `SentimentAnalyzer` adapter; strategy context unchanged | Port contract and ADR |
| Binance WebSocket disconnects | Reconnect, detect gaps, REST backfill, idempotent writes | Reconnect integration test |
| Explain a leaderboard result | Experiment records strategy version, parameters, dataset hash, fees, seed, and code revision | Reproducibility spec and experiment ledger |

## Reuse Inventory

There is no application code to reuse. The design reuses:

- `openspec/config.yaml` for artifact and apply rules
- `openspec/github-issues.md` for issue, branch, commit, PR, and CI conventions
- `AGENTS.md` for the agent operating contract
- `.agents/references/avoiding-ai-slop.md` for the quality rationale

The Go standard library is the default. Third-party packages are limited to the
dependencies listed below. No ORM, web framework, or message broker is introduced.

## Decisions

### 1. One Go module, one binary, two roles

Use a single Go module with one entrypoint, `cmd/lab`, exposing `api` and `worker`
subcommands. Docker Compose runs two services from the same image with different commands.

- **Why:** one wiring path, one configuration loader, one migration path, and an explicit
  realtime/batch split without distributed-system overhead.
- **Alternatives considered:** separate `cmd/api` and `cmd/worker` binaries duplicate
  wiring; microservices add deployment and failure modes without helping the grading
  scenarios; a single process weakens the worker-scaling story.
- **Trade-off:** the binary carries both roles. This is acceptable for the demo and keeps
  the image small.

### 2. Bounded-context packages with an enforced dependency rule

```text
cmd/lab/
internal/
  kernel/            Candle, Signal, Timeframe, Money (no business logic)
  market/            domain, ports, service, adapters/binance, adapters/postgres, adapters/replay
  strategy/          domain, registry, composite, plugins/{ma,rsi,bollinger,supportresistance,sentiment}
  backtest/          domain, engine, evaluator, service
  search/            domain, generator, random, service
  leaderboard/       service, store
  news/              domain, service, adapters/rss, adapters/sentiment, store
  platform/          config, db, queue, httpserver, ws, observability
migrations/
web/
```

Dependency rule: interfaces (`cmd`, HTTP, WS, worker) depend on application services;
application services depend on domain and consumer-defined ports; adapters implement ports
and depend inward. A bounded context may use another context's public port, never its
adapters. `internal/kernel` stays dependency-free.

- **Why:** this is the boundary that lets a new strategy, exchange, search method, or
  sentiment model be added without touching unrelated modules.
- **Alternatives considered:** one layered `internal/domain` tree becomes a dumping ground
  and hides bounded contexts; feature folders without a dependency rule rely on discipline
  alone.
- **Enforcement:** `golangci-lint` with `depguard` rules rejects forbidden imports. The
  rule is reviewable and runs in CI.

### 3. Postgres as store and queue

Postgres holds candles, strategy definitions, experiments, trades, search runs, jobs,
leaderboard entries, news, sentiment results, and snapshots. Jobs use a table with
`FOR UPDATE SKIP LOCKED`, attempts, `run_after`, lock owner, and last error.

- **Why:** one operational dependency, transactional consistency between an experiment and
  its trades, and enough throughput for 100-500 candidates per run.
- **Alternatives considered:** Redis or RabbitMQ add a second stateful service; Kafka adds
  operational cost with no driver in this project.
- **Trade-off:** the database becomes a contention point. Short transactions, partial
  indexes on job status, and a bounded worker count keep it acceptable.

UI-visible events (leaderboard updates, search progress) use Postgres `LISTEN/NOTIFY`.
Clients that reconnect refetch, so a missed notification is not fatal.

### 4. The realtime role owns market ingestion

`api` runs the HTTP server, WebSocket hub, and the single market-data ingester. `worker`
runs search orchestration, backtest jobs, and news/sentiment jobs. Both read candles from
Postgres; only `api` writes live candles.

- **Why:** the live path has the lowest latency and one exchange connection, while the
  batch path can scale independently. This is a two-role split by runtime concern, not by
  domain.
- **Alternatives considered:** a separate ingester adds a third process; ingesting in every
  worker duplicates connections and writes; sending candles through `NOTIFY` adds database
  load to the hot path.
- **Trade-off:** one active ingester. The demo runs one `api` instance. If it is scaled
  later, a Postgres advisory lock elects the ingester; this is not required for the demo.

### 5. 1m base candles with on-write aggregation

Store 1m candles as the base and write 5m, 15m, 1h, and 4h aggregates when a base interval
closes. Upserts are idempotent on `(symbol, timeframe, open_time)`. An aggregate is marked
open until all base candles in its interval are final.

- **Why:** one source of truth for closes, consistent aggregation, and fewer exchange
  streams.
- **Alternatives considered:** subscribing to each timeframe independently creates
  duplicate state and inconsistent closes.
- **Trade-off:** aggregation is extra write work. At two symbols, four aggregates, and 90
  days, the volume is small.

### 6. Strategy plugin contract and compile-time registry

```go
type Signal int // BUY, HOLD, SELL

type Context struct {
    Symbol     string
    Timeframe  string
    Candles    []Candle
    Indicators Indicators
    Sentiment  *SentimentSnapshot
    Position   PositionState
}

type Strategy interface {
    Analyze(Context) Signal
}
```

Strategies are pure: no I/O, no database, no HTTP, no clock. A definition declares id,
name, version, category, parameter schema, and a factory. The registry is populated at
startup by explicit registration; a `plugins/all` package blank-imports built-ins.

- **Why:** compile-time registration is deterministic, testable, and safe. It satisfies the
  “add a strategy without changing the engine” scenario.
- **Alternatives considered:** Go's `plugin` package is platform-limited and version
  fragile; reflection-based discovery hides dependencies.
- **Trade-off:** adding a strategy requires a rebuild. That is acceptable and preferable
  for a single deployable.

Composite strategies implement the same `Strategy` interface and hold child strategies
plus a `CombinationPolicy`. Majority is the default; weighted score is available with
configurable weights and thresholds (default thresholds ±0.3). A tie returns HOLD. The
contract suite registers a test-only strategy through the public registry to prove that
adding a strategy such as MACD requires no engine change.

### 7. Backtest semantics

The engine walks candles in ascending open-time order:

- A signal is computed from candle `N` after it closes.
- Execution happens at the open of candle `N+1`, adjusted by slippage.
- At most one position is open.
- Long and short are simulated; shorting is not a real borrow.
- Position notional is 100% of current equity, with no leverage.
- A reversal closes the current position and opens the opposite.
- An open position at the end is marked to market at the final close.
- Fees and slippage are configured in basis points per side.
- Experiments store a dataset content hash so a changed candle set cannot reuse an old
  result.
- Indicators are computed once per dataset and parameter set and reused across candidates;
  this is the main performance lever as search volume grows.

- **Why:** explicit, testable behavior that produces comparable metrics.
- **Alternatives considered:** vectorized backtesting is faster but obscures execution
  semantics; it is a future optimization, not the MVP.
- **Trade-off:** no funding or liquidation makes short results optimistic. This is recorded
  as an explicit simplification in an ADR.

### 8. Search orchestration and workers

A `search.run` orchestrator job generates candidates, writes them to `search_candidates`,
enqueues `backtest.execute` jobs, and waits for results. Stop conditions are maximum
candidates, maximum duration, and no improvement after N iterations; the default
no-improvement limit is 50. Pause is a database flag checked between candidates. A failed
candidate is recorded and does not stop the run.

- **Why:** the orchestrator does not call the backtester directly, so replacing it or
  scaling workers does not change the backtest contract.
- **Alternatives considered:** an in-memory loop is simpler but loses pause/resume and
  crash recovery.
- **Trade-off:** polling for results adds a small delay. A 250 ms poll or `LISTEN/NOTIFY`
  is sufficient at this scale.

A future domain-guided generator implements the same candidate interface and uses strategy
category metadata (trend, momentum, volatility, structure, information) to require
diversity. It is not built in this change, but the generator boundary and category field
exist so it can replace random search without touching the backtester.

Scaling to 100,000 candidates does not change the architecture: add stateless workers,
partition the job table by status or context, batch result writes, reuse the indicator
cache, and aggregate only the leaderboard read model. The queue, evaluator, and ranking
contracts stay the same.

### 9. Leaderboard read model

Entries are keyed by `(symbol, timeframe, dataset_start, dataset_end)`. On experiment
completion, the ranking service recomputes the context's top-K and writes a read model.
Raw metrics remain in `experiments`, so a score change re-ranks without re-running
backtests.

Default score:

```text
return_component = clamp((total_return_pct + 100) / 200, 0, 1)
win_component    = clamp(win_rate, 0, 1)
risk_component   = 1 - clamp(max_drawdown_pct / 50, 0, 1)
score            = 100 * (0.5*return_component + 0.2*win_component + 0.3*risk_component)
```

Ties break by higher total return, then lower maximum drawdown, then earlier completion.
Entries expose the score plus total return, net profit or loss, win rate, maximum drawdown,
trade count, profit factor, and Sharpe ratio. Clients can sort by return, win rate, maximum
drawdown, or Sharpe from stored metrics without re-running backtests.

- **Why:** bounded, documented, comparable within a context, and independent of strategy
  implementation.
- **Alternatives considered:** a SQL materialized view is harder to reconfigure; computing
  ranks on every read costs more as experiments accumulate.
- **Trade-off:** the read model is eventually consistent. UI updates arrive after the
  experiment transaction commits.

### 10. News and in-Go sentiment

News ingestion is an adapter behind a `NewsProvider` port. The first adapter reads one
configurable RSS feed. Items are normalized, deduplicated by canonical URL, and stored.
A `SentimentAnalyzer` port classifies text. The MVP implementation is a small logistic
regression or Naive Bayes classifier trained offline on a labeled English financial-news
dataset; weights are embedded in the binary. No training occurs at runtime.

Sentiment snapshots aggregate item scores per coin over a configurable window (default
1h), use published time rather than crawl time, and carry a generation timestamp. The same
snapshot reports positive, neutral, and negative counts and percentages so the demo can
show the news distribution. A sentiment strategy reads the snapshot from strategy context;
it never calls the model.

Sentiment runs in the worker as a module, not as a separate service. This keeps the demo
deployment to two roles and avoids a second runtime; the `SentimentAnalyzer` port allows a
Python sidecar or hosted model to be extracted later without changing strategies. The ADR
records this decision and its trade-off.

- **Why:** demo-safe, offline, and replaceable. The port preserves the option of a Python
  sidecar or hosted API later.
- **Alternatives considered:** Python sidecar adds a runtime and model packaging; hosted
  API adds network and cost risk during grading.
- **Trade-off:** model quality is lower than a transformer. The project is graded on
  architecture, and the boundary is the point.

### 11. Thin frontend

React + TypeScript + Vite with Lightweight Charts. The dashboard consumes REST for initial
state and one WebSocket for live updates. It renders four charts, strategy controls,
leaderboard, trades, news, and search progress. It performs no strategy, backtest, or
ranking computation.

The approved direction is a **dark research terminal**: near-black surfaces, one lime
accent, Inter for UI, JetBrains Mono for data, a 2x2 chart grid, a collapsible inspector,
and no subscription/account chrome. The audit and screen blueprints live in
`docs/design/ui-audit.md`; tokens live in `docs/design/design-tokens.json`.

**UI design gate:** UI v0.1 was approved on 2026-11-25. The approved mockup is
`docs/design/mockups/crypto-strategy-lab.html`, the approval record is
`docs/design/approvals.md`, and the change's `.openspec.yaml` carries
`x-ui-approval: approved`. Frontend implementation may now follow that mockup. Any
material layout, component, or feature change requires a new approval. The five demo
screens are a feature inventory, not the visual source of truth.

- **Why:** the chart ecosystem and realtime interaction are the frontend’s real job; a
  server-rendered UI would fight the four live charts.
- **Alternatives considered:** HTMX is lighter but weaker for rich chart interactions;
  ECharts is capable but heavier for this scope.
- **Trade-off:** a JavaScript build and a second language in the repository. The boundary is
  explicit and the frontend remains replaceable.

### 12. Observability and CI

Structured logs use `log/slog` with request, job, run, and experiment IDs. Prometheus
metrics cover candle ingestion, reconnects, gaps filled, queue depth, job duration and
failures, candidate failures, experiment duration, news failures, sentiment failures, and
WebSocket clients. Search-run status, candidates tested, and the current top strategy per
context are exposed through the status API and the dashboard. Health and readiness
endpoints are separate. `pprof` is enabled only in development.

GitHub Actions jobs: `spec`, `lint`, `unit`, `integration`, `build`, `web`, and
`docs`. Architecture rules, contract tests, golden backtests, reconnect simulation, queue
concurrency, and news failure isolation run there. Local test execution is not part of the
workflow.

## Domain Events

The realtime path uses in-process events, cross-process work uses the job queue, and
UI-visible state changes use Postgres `NOTIFY` so `api` can fan out over WebSocket. The
event catalog names the module boundaries without adding a broker:

| Event | Producer | Consumer |
|---|---|---|
| `MarketPriceUpdated`, `CandleClosed` | market ingestion | indicator/strategy runtime, WS hub |
| `StrategyGenerated` | search orchestrator | backtest queue |
| `BacktestStarted`, `BacktestCompleted` | worker | progress, ranking |
| `StrategyEvaluated` | evaluator | leaderboard |
| `LeaderboardUpdated` | ranking | API/WebSocket |
| `NewsCollected` | news ingestion | sentiment pipeline |
| `SentimentAnalyzed` | sentiment pipeline | snapshot store, strategy context |

This is event-driven integration, not a distributed event bus. The transport changes with
the boundary, while the event names stay stable.

## Data Model

Key tables and constraints:

- `candles(symbol, timeframe, open_time, open, high, low, close, volume, is_final)` with
  primary key `(symbol, timeframe, open_time)`.
- `strategy_definitions(id, name, version, category, params_schema, params, created_at)`
  with unique `(name, version)`; rows are immutable.
- `experiments(id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
  strategy_definition_id, combination, fees_bps, slippage_bps, seed, engine_version,
  code_revision, status, metrics, created_at, completed_at)`.
- `trades(experiment_id, seq, side, entry_time, entry_price, exit_time, exit_price,
  quantity, pnl, fees, exit_reason)`.
- `search_runs(id, symbol, timeframe, dataset_start, dataset_end, method, config, seed,
  status, tested, failed, stop_reason, created_at, started_at, completed_at)`.
- `search_candidates(id, run_id, candidate_hash, definition, status, experiment_id, error)`
  with unique `(run_id, candidate_hash)`.
- `jobs(id, kind, payload, status, attempts, run_after, locked_by, locked_at, last_error,
  created_at)`.
- `leaderboard_entries(context_key, rank, score, experiment_id, updated_at)`; rows join
  experiment metrics rather than duplicating them.
- `news_items(id, url, title, content, source, published_at, crawled_at, related_coins,
  created_at)` with unique `url`.
- `sentiment_results(news_id, label, score, model_version, created_at)`.
- `sentiment_snapshots(coin, window_start, window_end, score, label, positive_count,
  neutral_count, negative_count, distribution, generated_at)`.

Times are UTC. Candle open times are the identity. Prices and volumes use `numeric` in
Postgres and `float64` in the engine for the MVP; metric tests use an epsilon tolerance.
If exact accounting becomes a requirement, the engine can move to decimal arithmetic
without changing the specs.

## Execution Semantics

- **Position sizing:** quantity = equity / execution price; 100% notional; no leverage.
- **Fees:** `fees_bps` applied to entry and exit notional.
- **Slippage:** `slippage_bps` moves the execution price against the position.
- **Reversal:** close the current position, then open the opposite at the same execution
  event.
- **End of data:** close any open position at the final candle close for metrics.
- **Total return:** final equity / initial equity - 1.
- **Net profit or loss:** sum of closed-trade profit and loss after fees and slippage, in
  quote currency.
- **Dataset identity:** a content hash of the exact candle set used by the experiment.
- **Win rate:** winning closed trades / closed trades.
- **Maximum drawdown:** largest peak-to-trough decline of the mark-to-market equity curve.
- **Trade count:** closed trades.
- **Profit factor:** gross profit / gross loss; null when gross loss is zero.
- **Sharpe ratio:** mean per-candle equity return / standard deviation × sqrt(candles per
  year), risk-free rate zero; null when standard deviation is zero.
- **No trades:** trade count zero, return zero, win rate zero, drawdown zero, profit factor
  null, Sharpe null.

## Public API Surface

REST:

- `GET /api/symbols`
- `GET /api/candles?symbol=&timeframe=&start=&end=`
- `GET /api/strategies`
- `POST /api/experiments`
- `GET /api/experiments/{id}`
- `GET /api/experiments/{id}/trades`
- `GET /api/leaderboard?symbol=&timeframe=&start=&end=&k=&sort=return|win_rate|drawdown|sharpe`
- `POST /api/search-runs`
- `GET /api/search-runs/{id}`
- `POST /api/search-runs/{id}/pause`
- `POST /api/search-runs/{id}/resume`
- `GET /api/news?coin=&limit=`
- `GET /api/sentiment?coin=&window=`
- `GET /api/sentiment/distribution?coin=&window=`
- `GET /healthz`, `GET /readyz`

WebSocket `/ws`: subscribe and unsubscribe to candle, leaderboard, search-progress, and
news/sentiment topics. Errors use `{code, message, details}`. There is no authentication in
this change.

## New Dependencies

| Dependency | Justification |
|---|---|
| `github.com/jackc/pgx/v5` | Postgres driver and pooling; avoids an ORM |
| `github.com/coder/websocket` | Maintained WebSocket implementation with context support |
| `github.com/prometheus/client_golang` | Metrics required for observability evidence |
| `github.com/pressly/goose/v3` | Embedded SQL migrations with a simple CLI |
| `github.com/testcontainers/testcontainers-go` | Integration tests against real Postgres |
| `golangci-lint` (CI tool) | Includes `depguard` for architecture enforcement |
| `react`, `react-dom`, `typescript`, `vite` | Dashboard build |
| `lightweight-charts` | Candlestick and overlay rendering |

No new runtime dependency is added for sentiment; the classifier and its weights are
compiled into the Go binary. Training is an offline Go command, not a deployed service.

## New Files

The change creates the module, the package tree above, SQL migrations, CI workflows, the
React dashboard, and the operational files (`Dockerfile`, `docker-compose.yml`, `.env.example`,
`README.md`, `docs/adr/`). Entrypoints are `cmd/lab/main.go`, `migrations/`, `web/`, and
`.github/workflows/`. No existing files are deleted or replaced.

## Risks / Trade-offs

- **Live Binance only** → a network or exchange outage breaks the demo. Mitigation:
  reconnect/backfill, visible stale states, and a replay adapter used by deterministic
  tests. The demo remains live by choice.
- **Long/short without funding or liquidation** → short results are optimistic. Mitigation:
  record the simplification in an ADR and keep the execution model configurable.
- **In-Go sentiment quality** → lower accuracy than a transformer. Mitigation: neutral
  fallback, confidence score, and a port that allows a sidecar or hosted model later.
- **4-6 week scope** → the MVP is large. Mitigation: walking skeleton first, no optional
  extensions, and a strict phase order.
- **Single ingester in `api`** → no high availability. Mitigation: one instance for the
  demo; an advisory-lock leader election is the documented path if scaled.
- **Postgres queue contention** → workers can contend on jobs. Mitigation: partial indexes,
  short transactions, bounded worker count, and queue-depth metrics.
- **Float precision** → metrics may differ at the last decimal. Mitigation: epsilon-based
  tests and documented rounding; decimal arithmetic is a contained future change.
- **Slow WebSocket clients** → unbounded buffers can grow memory. Mitigation: per-client
  buffered channels with conflation/drop and a heartbeat.

## Migration Plan

This is a new deployment, so there is no data migration. The implementation order is:

1. Module, configuration, Postgres, migrations, CI, and Compose.
2. Market data ingestion and one live chart (walking skeleton).
3. Strategy contract, registry, built-ins, and composite policies.
4. Backtest engine, evaluator, and experiment ledger.
5. Durable queue, search orchestrator, leaderboard, and progress events.
6. News pipeline, in-Go sentiment, and sentiment strategy.
7. Frontend integration, reconnect hardening, load test, ADRs, README, and demo script.

Rollback is a revert of the merge; there is no production data to preserve. Migrations in
this change are additive. Compose volumes can be recreated for a clean demo.

## Documentation Deliverables

- **README:** install, run, architecture summary, and demo instructions.
- **Architecture document:** system context, container/module decomposition, component
  responsibilities, data flow, realtime flow, strategy flow, and search/backtest flow.
- **ADRs:** WebSocket transport and backpressure; 1m base candles and aggregation; plugin
  registry and versioning; Postgres queue and search/backtest separation; execution
  semantics and the simulated-short simplification; sentiment boundary and why it stays an
  in-process module for this change.
- **Demo script:** four live charts, strategy selection, search progress, leaderboard,
  trade selection and chart highlight, news sentiment distribution, adding the sentiment
  strategy, and rerunning the loop.
- **UI design pack:** `docs/design/ui-audit.md`, `docs/design/design-tokens.json`,
  `docs/design/mockups/crypto-strategy-lab.html`, and the approval record in
  `docs/design/approvals.md`.
