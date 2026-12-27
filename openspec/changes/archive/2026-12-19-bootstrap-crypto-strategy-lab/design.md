# Design

## Context

This document was established before the repository scaffold. PR2 now provides minimal
application entrypoints, tests, migrations, and a web shell. The proposal defines the
motivation and scope; the delta specs define observable behavior. This document defines
how the system is structured to satisfy those specs.

Fixed constraints from the decision phase:

- Python/FastAPI backend, approved by the repository owner on 2026-11-29
- 4-6 weeks to the final demo
- Docker Compose with Postgres; single-user dashboard
- Live Binance data for the demo
- Local verification in Ubuntu/Docker plus required GitHub Actions checks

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
- Runtime strategy hot-reloading or executing user-supplied code
- Funding, liquidation, margin, or leverage modeling
- Stop loss, take profit, trailing stop, or position sizing
- Domain-guided, genetic, Bayesian, or LLM-based search
- Runtime training of sentiment models
- Mobile client

## Architectural Drivers

| Driver | Mechanism |
|---|---|
| Modifiability | Consumer-defined ports, explicit startup registry, versioned definitions, import-boundary checks |
| Scalability | Stateless workers, Postgres job queue, precomputed indicator cache, partitionable jobs |
| Realtime | `api` owns ingestion, in-process hub, WebSocket fan-out, slow-client conflation |
| Reliability | Reconnect with backoff, gap backfill, idempotent upserts, job retries, bulkheads |
| Performance | One indicator computation per dataset/parameter set, bounded worker pool, indexed queries |
| Maintainability | Bounded contexts, pure domain, contract and golden tests, persistence behind ports |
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

At the design baseline, no application code was available for reuse; PR2 added the
minimal runtime scaffold around these boundaries. The design reuses:

- `openspec/config.yaml` for artifact and apply rules
- `openspec/github-issues.md` for issue, branch, commit, PR, and CI conventions
- `AGENTS.md` for the agent operating contract
- `.agents/references/avoiding-ai-slop.md` for the quality rationale

The Python standard library handles orchestration and process execution. Third-party
packages are limited to the inventory below; FastAPI and SQLAlchemy stay in adapters.
No external message broker is introduced. The reviewed findings are
`docs/proposal/frameworks_libraries_suggestion.md` and
`docs/proposal/proposal_overview_architecture_summary.md`.

## Decisions

### 1. One Python package, two runtime roles

Use one Python package, with FastAPI/Uvicorn for the API role and a separate worker
entrypoint from the same image. Docker Compose runs one API instance and bounded worker
instances. PostgreSQL remains the durable source of jobs and progress.

- **Why:** one backend language supports streaming I/O, numerical indicators, and
  pretrained sentiment inference while retaining the realtime/batch split.
- **Rejected alternative:** Go plus a Python sentiment sidecar adds a second backend
  runtime. A single process with only an in-memory queue loses restart recovery.
- **Trade-off:** numerical and model dependencies increase image size and startup cost.
  CPU-heavy work must run outside the API event loop.

### 2. Bounded-context packages with an enforced dependency rule

```text
backend/
  pyproject.toml
  src/lab/
    api.py            FastAPI application and lifecycle wiring
    worker.py         durable-job dispatcher and process-pool lifecycle
    kernel/           Candle, Signal, Timeframe, Money (no business logic)
    market/           domain, ports, service, Binance/Postgres/replay adapters
    strategy/         domain, registry, composite, built-in strategy plugins
    backtest/         domain, engine, evaluator, service
    search/           domain, random generator, service
    leaderboard/      service, store
    news/             domain, service, RSS and sentiment adapters, store
    platform/         config, db, queue, WebSocket, observability
  tests/
migrations/
web/
```

Dependency rule: interfaces (HTTP, WS, worker entrypoints) depend on application services;
application services depend on domain and consumer-defined ports; adapters implement ports
and depend inward. A bounded context may use another context's public port, never its
adapters. The kernel stays dependency-free. Strategy plugins cannot import database,
network, or framework modules. SQLAlchemy models and FastAPI request models stay at
their adapter boundaries; concurrent tasks do not share a database session.

- **Why:** this is the boundary that lets a new strategy, exchange, search method, or
  sentiment model be added without touching unrelated modules.
- **Alternatives considered:** one layered domain tree becomes a dumping ground
  and hides bounded contexts; feature folders without a dependency rule rely on discipline
  alone.
- **Enforcement:** Import Linter contracts and Ruff run in `CI / lint`; pytest contract
  tests prove that registration does not require engine changes.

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

Task 3.2 reuses the candle scope, aggregation, and range validation in `backend/src/lab/market/`
and the existing PostgreSQL candle repository. `market/binance.py` normalizes the combined Spot
kline stream and REST backfill. `market/service.py` owns reconnect and a bounded input queue per
symbol. Each symbol recovers from its last committed close. An empty context starts at the current
four-hour interval. Recovery verifies each page is complete before persisting it. The API publishes
through `platform/market_websocket.py` and sends final updates after commit. HTTPX and websockets
use their existing locked versions. The existing candle key supports this flow without a schema change.

### 6. Strategy plugin contract and explicit startup registry

Each strategy implements `analyze(context) -> Signal`, where Signal is BUY, SELL,
or HOLD. Context contains symbol, timeframe, candles, precomputed indicators, optional
sentiment snapshot, and position state. Typed Python domain objects and a Protocol or
abstract base contract keep framework request models outside the strategy domain.

Strategies are pure: no I/O, no database, no HTTP, no clock. A definition declares id,
name, version, category, parameter schema, and a factory. The registry is populated at
startup by explicit registration. New strategy code is deployed and processes restarted;
this does not promise runtime hot-loading.

- **Why:** explicit registration is deterministic and testable. It satisfies the
  “add a strategy without changing the engine” scenario.
- **Alternatives considered:** filesystem discovery and dynamic execution hide
  dependencies and are unnecessary for this MVP.
- **Trade-off:** adding a strategy requires a deployment/restart.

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
- Any open position is force-closed at the final candle close. The closure applies the configured exit slippage and fee, is included in closed-trade metrics, and increments the closed-trade count.
- Fees and slippage are configured in basis points per side.
- Experiments store a dataset content hash so a changed candle set cannot reuse an old
  result.
- Indicators are computed once per dataset and parameter set and reused across candidates;
  this is the main performance lever as search volume grows.

The built-in strategies calculate their initial indicator set with Python's standard
library so the core engine does not add a numerical dependency. Moving average uses simple
rolling means; RSI uses the arithmetic mean of gains and losses over the configured period
(with a flat window at 50, a no-loss window at 100, and a no-gain window at 0); Bollinger
Bands use the population standard deviation; support/resistance uses the previous configured
number of candle highs and lows, excluding the current candle. These choices are implementation
conventions for deterministic fixtures, not additional product requirements. Each strategy
reads only candles in its context. The engine and evaluator remain custom Python modules so
execution rules and strategy boundaries are explicit, rather than coupled to a backtesting DSL.
A supplied context may reuse these scalar cache keys: `sma:<window>`, `rsi:<period>`,
`bollinger_bands:<period>:<standard-deviations>:lower|upper`, and
`support_resistance:<lookback>:support|resistance`. Missing cached values fall back to the
strategy's bounded candle calculation; invalid supplied values produce HOLD. Task 3.6 owns
dataset/parameter-level cache construction and reuse after the task 3.1 market history contract.

- **Why:** explicit, testable behavior that produces comparable metrics.
- **Alternatives considered:** vectorized backtesting is faster but obscures execution
  semantics; it is a future optimization, not the MVP.
- **Trade-off:** no funding or liquidation makes short results optimistic. This is recorded
  as an explicit simplification in an ADR.

### 8. Search orchestration and workers

A bounded search-step job generates one candidate and enqueues one candidate-evaluation job;
it does not wait for evaluation. Candidate evaluation calls the existing backtest and metrics
contracts and stores the experiment result. Stop conditions are maximum candidates, maximum
duration, and no improvement after N iterations. Each run requires an explicit limit.
Pause is a durable run state checked between candidates. A failed candidate is recorded and
does not stop the run.

- **Why:** the orchestrator does not call the backtester directly, so replacing it or
  scaling workers does not change the backtest contract.
- **Alternatives considered:** an in-memory loop is simpler but loses pause/resume and
  crash recovery.
- **Trade-off:** polling for work adds a small delay; PostgreSQL remains the durable source
  of progress and notifications are only hints.

A future domain-guided generator implements the same candidate interface and uses strategy
category metadata (trend, momentum, volatility, structure, information) to require
diversity. It is not built in this change, but the generator boundary and category field
exist so it can replace random search without touching the backtester.

Task 3.8 reuses `StrategyDefinition`, the existing registry's parameter validation,
the immutable definition repository, and the backtest/evaluation contracts.
`backend/src/lab/search/random.py` samples version-pinned combinations lazily, choosing
at most one parameter/version set per strategy identity; a repeated candidate is evaluated
once per run. `backend/src/lab/search/bounds.py` records explicit positive stop limits and
reasons, while `backend/src/lab/search/service.py` consumes candidate/evaluation contracts
without changing the engine. The bounded runner checks elapsed time before skipping a
repeated candidate so duplicates cannot postpone a duration limit. No public route,
dependency, migration, or deletion is added.
Eagerly materializing the full power set was rejected because parameter variants multiply
the search space before any configured stop condition can take effect.

Workers dispatch pure, picklable backtest inputs to a bounded ProcessPoolExecutor.
Database sessions, sockets, and event-bus objects do not cross process boundaries.
The parent persists results and emits events after commit. A bounded asyncio.Queue may
buffer local work, but never replaces durable jobs. In-flight submissions are limited;
pause stops new submissions and retains completed results and stop-condition progress.
Expired job leases are reclaimed and completion is idempotent after a worker crash.

Task 3.9 keeps each durable handler bounded instead of letting an orchestrator wait for
backtest jobs. PostgreSQL stores a run's immutable strategy versions, search limits,
dataset hash, progress cursor, and two job classes: `search_step` and
`candidate_evaluation`. A search step enqueues at most one candidate evaluation and
acknowledges; a candidate handler evaluates one candidate and commits its experiment,
job outcome, and run progress together. `FOR UPDATE SKIP LOCKED` claims jobs under
30-second owner-fenced leases; expired work is retried after 5 and 30 seconds and fails
the run after three attempts. A persistent dispatch cursor alternates nonempty job classes.
Run creation and initial job enqueue commit together. The search seed uses the existing
signed 32-bit experiment seed range.

Pause immediately stops further dispatch for the run when no candidate owns a live lease.
If a candidate is active, the run reports `pause_requested`; the valid lease owner, or a
worker reclaiming that expired job, commits its result before transitioning the run to
`paused`. Queued candidate work remains durable, and resume claims that work before
generating another candidate. Persisted candidate indexes and progress make restart
independent of process memory. Before creating an experiment, the worker reloads the
recorded candle range and verifies its content hash. Missing or changed input fails the run
with `dataset_changed`. The experiment records the evaluating worker's engine version and
source revision. Evaluation failures are recorded at the backtest boundary. Database
and worker failures use the job retry policy.

The run persists the start of its active interval and accumulated active seconds. The
clock stops when the run acknowledges a pause and restarts on resume. At the duration
deadline the worker completes the run without persisting an unfinished candidate.
A running process-pool call can finish after the deadline. The worker holds its single
execution slot until that call returns, which bounds the work submitted to the pool.
Resetting the start timestamp on resume was rejected because it would replace the
timestamp reported to clients.

Reuse inventory: seeded generation and stop conditions in
`backend/src/lab/search/{random,bounds}.py`; strategy version resolution in
`backend/src/lab/strategy/resolution.py`; simulation, metric evaluation, experiment
recording, and candle history in their existing `backend/src/lab/{backtest,market}`
repositories; PostgreSQL and psycopg already used by the API and worker. The chosen
approach adds one queue migration, queue/orchestration modules, API run controls, and
worker polling/lease renewal. It adds no dependencies, external queue, new worker role,
or UI. An in-memory orchestration loop that waits for candidate results was rejected
because it cannot recover its progress and occupies bounded execution capacity.

100,000 candidates is an architecture discussion, not a proven capacity target. Scaling
requires CPU, memory, serialization, database contention, and queue latency measurements
before changing process counts, batching, caching, or partitioning. Increasing
max_workers alone does not establish capacity.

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

Task 3.10 reuses the stored experiment metrics and immutable strategy parameter snapshot.
The ranking adapter rebuilds the affected `(symbol, timeframe, dataset_start, dataset_end)`
read model after experiment commit, retaining only completed rows with every required
metric present and non-null. API reads support Top-K and metric ordering from those stored
values and use the last materialized scores. Changing the score formula rebuilds ranks
without running the backtester. A transaction-scoped PostgreSQL advisory lock per context
serializes refreshes before reading experiments to prevent stale rankings and duplicate
inserts. The pure ranking module applies the score components and tie-break order above.
The existing experiment API refreshes rankings after saving. `GET /api/leaderboard`
accepts the context, sort, direction,
and limit and returns traceable rows. Migration
`migrations/versions/0005_leaderboard.py` adds the ranked read model; the new
`backend/src/lab/leaderboard/` modules separate entry values, pure ranking, and PostgreSQL
materialization. No dependency or external service is introduced, and no existing
implementation is deleted.

### 10. RSS news and pretrained sentiment

HTTPX fetches SEC Press Releases RSS (`https://www.sec.gov/news/pressreleases.rss`,
public domain, requester-identifying `User-Agent`, one bounded HTTP GET <= 2 MB, 10s
timeout) and normalizes metadata and summary (`title` + `description`/summary, never full
HTML scraping) behind the `NewsProvider` port. `related_coins` is tagged deterministically
via keyword/ticker matching (`BTC`/`Bitcoin` -> `BTCUSDT`, `ETH`/`Ethereum` -> `ETHUSDT`;
empty list if neither matches). Items are append-only and deduplicated by `(source, canonical_url)`;
duplicates keep the original stored item without mutating history.

A `SentimentAnalyzer` adapter uses Hugging Face Transformers and PyTorch with `ProsusAI/finbert`
pinned to Hugging Face commit `4556d13015211d73dccd3fdd39d39232506f3e43` (Apache-2.0;
`transformers` Apache-2.0; `torch` BSD-3-Clause). Model weights are not committed to Git;
the pinned revision is cached locally for demo runs, while CI (`CI / unit`, `CI / integration`)
uses a deterministic fixed-output stub/replay `SentimentAnalyzer` implementing the same port.
Runtime training and an offline training command are unnecessary.

With `score_mapping_version = "v1"`, `label = argmax(POSITIVE, NEUTRAL, NEGATIVE)`,
`confidence = max probability` in `[0, 1]`, and `score = 0.0` if `NEUTRAL` else
`P(POSITIVE) - P(NEGATIVE)` in `[-1, 1]`. Model revision and score-mapping version are
recorded on every result. Confidence is not a direction or a signed sentiment score.

Sentiment snapshots aggregate item scores per coin over a configurable window `W` (default
1h) at decision time `T` using point-in-time eligibility: an item is eligible iff
`published_at > T - W`, `published_at <= T`, and `crawled_at <= T`. Each persisted
`sentiment_snapshot` records `(coin, as_of_time, window_duration, model_version,
score_mapping_version, item_count, score, label, input_hash, created_at)` where
`input_hash` is SHA-256 over the sorted `(news_id, model_version, score_mapping_version)`
tuples. The same snapshot reports positive, neutral, and negative counts and percentages so
the demo can show the news distribution. A sentiment strategy reads the snapshot from strategy
context; it never calls the model.

Inference runs outside the API event loop with separately bounded execution capacity,
so slow news/model work cannot consume all backtest slots. Model failure leaves the
article unclassified; it must not be replaced with an invented neutral result.

- **Why:** a pretrained financial model removes project-specific model training while
  retaining a replaceable analyzer boundary and one backend language.
- **Rejected alternative:** a custom trained classifier adds training/data work; hosted
  inference adds a demo-time network dependency.
- **Trade-off:** model downloads, CPU/memory use, license obligations, and crypto-domain
  quality need review. CPU throughput is unmeasured; no latency claim is made.

### 11. Thin frontend

**News integration (issue #12, 2026-12-16):** Reuse the merged issue #11
`lab.news` repositories, pinned model/mapping identities, snapshot aggregation, and
the issue #12 pure sentiment strategy; do not duplicate collection or inference.
Implement the already planned read routes `/api/news`, `/api/sentiment`, and
`/api/sentiment/distribution` in `backend/src/lab/api.py`, with database reads in
`backend/src/lab/news/persistence.py`. Reads never fetch a provider or load a model.
News returns the latest stored items with their pinned classification or null,
publication/crawl times, and total/unclassified counts for the requested window. The API defaults
to 1h; the News workspace requests 24h.
Use the approved publication/first-seen cutoff. Order by publication descending,
then URL and source ascending; default to the existing repository limit of 50
and cap the HTTP list at 100 (the existing classification batch size). Snapshot
and distribution reads accept the planned positive window duration in seconds,
default 3600, and return their UTC as-of boundary and pinned provenance. Database
failures return generic 503 errors; they never become an empty or neutral result.

Reuse the approved v0.2 News composition and tokens in
`docs/design/mockups/crypto-strategy-lab-v0.2.html` and its 2026-12-13 approval
in `docs/design/approvals.md`: BTCUSDT/1h context, sentiment filter with counts,
article list/reader, classification disclosure, and Pipeline drawer. The list
may be capped; disclose that the distribution covers the whole window. Unclassified
articles retain null sentiment. Pipeline evidence reports stored/classified counts
and observed crawl times, not invented collection attempts, queue health, or retry times.
Move Discovery's existing `readJson` function to `web/src/api.ts` for both consumers,
deleting the private duplicate. Add `web/src/components/News.tsx` and its behavior test,
plus `backend/tests/integration/test_news_api.py`; extend the existing web proxy allowlist and tests, App navigation,
and stylesheet. Reuse existing request cancellation and native dialog/focus patterns.
Reject inference in a GET handler or React, and reject fabricated production articles.
No new dependency, configuration option, migration, model asset, or UI control is added.

**History disclosure reconciliation (2026-12-18):** The merged trace evidence panel covered
desktop candles and execution labels. Reuse its existing History details button at every width,
initially collapsed, and remove the viewport-only match-media state. This preserves the existing
evidence and paging controls while leaving the chart visible until the user requests details.

React + TypeScript + Vite with Lightweight Charts. The dashboard consumes REST for initial
state and one WebSocket for live updates. It renders four charts, strategy controls,
leaderboard, trades, news, and search progress. It performs no strategy, backtest, or
ranking computation. React hooks own view state. Tailwind CSS, shadcn/ui components,
and Lucide icons implement approved tokens/components without authorizing layout
changes. Next.js and Zustand are unselected alternatives. Use one browser WebSocket
with topic subscriptions, not one socket per chart.

The approved direction is a **light instrument ledger**: drafting-paper surfaces, one
petrol selection accent, Instrument Sans for UI, IBM Plex Mono for data, a 2x2 chart grid,
a collapsible context drawer, a context bar with an evidence details popover, a recent-run
ledger, and no
subscription/account chrome. The audit and screen blueprints live in
`docs/design/ui-audit.md`; the current tokens live in
`docs/design/mockups/design-tokens-v0.2.json`.

**UI design gate:** UI v0.2's original direction was approved on 2026-12-08. The mockup is
`docs/design/mockups/crypto-strategy-lab-v0.2.html`, the component and state sheet is
`docs/design/mockups/crypto-strategy-lab-v0.2-spec.html`, the approval record is
`docs/design/approvals.md`, and the change's `.openspec.yaml` carries
`x-ui-approval: approved` and `x-ui-version: v0.2`. The owner approved the current
mockup and its listed revisions on 2026-12-13. The dated narrow approvals below
describe their historical scope. On 2026-12-12
at 10:50 ICT, the owner approved only the light v0.2 four-chart base in draft
PR #30 as a partial implementation. This scoped exception is recorded in
`docs/design/approvals.md`; it does not open the global UI gate, approve
trade markers or indicator/strategy overlays, or complete task 3.3. The subsequent
Discovery full-height workspace, compact headers, and refinements in
`docs/design/review/ui-review-v0.2.md` are approved as recorded in
`docs/design/approvals.md`; the measured implementation contract is
`docs/design/review/implementation-handoff-v0.2.md`; frontend implementation
follows that approved version. The additional animation reference is
`docs/design/mockups/crypto-strategy-lab-v0.2-motion.html`; its reuse inventory, timing,
focus, and reduced-motion contracts are in the handoff. The UX research supplement is
`docs/design/mockups/crypto-strategy-lab-v0.2-ux.html`; the same handoff records its context,
run-state, Top-K, disclosure, and accessible-feedback contracts. Both supplements are
included in the 2026-12-13 approval. Any material layout, component, or feature change requires a new
approval. UI v0.1 is historical; the five demo screens are a feature inventory,
not the visual source of truth.

**UI reconciliation onto current main (2026-12-13):** The owner selected porting the
remaining UI changes while retaining main's existing trace API after PRs #30–#34
independently supplied charts, Discovery, trades, and historical overlays.

- Reuse inventory: `web/src/App.tsx` owns navigation, chart contexts, selected trades,
  trace launch/status, and inspector evidence; `web/src/components/Discovery.tsx`
  owns leaderboard polling and result inspection; `web/src/components/ChartPanel.tsx`
  and `web/src/market/traceData.ts` own immutable trace pages and chart lifecycle.
  Reuse their existing regression tests and `web/src/components/Icon.tsx` glyphs.
- Port the approved 48px command bar, 36px context bar, workspace command dialog,
  evidence disclosure, and collapsible 300px inspector. Keep chart contexts independent;
  the context disclosure lists their actual selections rather than implying one shared
  market range. Opening a trace reveals the existing inspector automatically.
- Replace the duplicated rail/tab navigation and permanently reserved inspector space.
  At 1280px and below, the open inspector overlays the workspace; it remains reachable
  by keyboard and its close/Escape action returns focus to the Context control.
  Narrow and short layouts retain reachable controls and local chart scrollers.
- Reject replacing the merged components with the earlier parallel implementation:
  that would discard the paged 90-day trace lifecycle and its tests. In particular,
  retain the approved bounded worker and `/trace` routes from
  `docs/design/review/historical-overlay-trace-api-contract.md`; do not add synchronous
  replay or an `overlays` field to experiment-detail responses.
- No new dependencies, public APIs, migrations, configuration options, or files are
  required. Search execution, a standalone backtest workbench, news/sentiment, and
  invented run-ledger data are outside this reconciliation. Existing unimplemented
  destinations remain disabled; this does not complete tasks 3.3, 3.11, or 3.14.

**Chart lifecycle and trace completion (issue #12, 2026-12-16):** Reuse
`web/src/components/ChartPanel.tsx`, `web/src/market/marketData.ts`, the immutable
trace consumer, and the existing chart/Discovery/App tests. Retain the existing
20-candle live window in React as well as the chart, use incremental chart updates
for an ordered last-bar change, and replace the snapshot when the window rolls or
history changes. Aborted history responses cannot commit. Missing volume uses a
whitespace bar, preserving candle alignment and the visible gap until it leaves
the retained window. Historical pages remain separate and retain their existing limits.

Draw engine-provided `sma:`, `bollinger_bands:`, and `support_resistance:` price
series at verified candle times; missing indicator values remain whitespace. RSI
is not plotted on the price scale. Reuse the approved petrol/signal colors. Each
series belongs to the chart instance and is removed when its trace/context changes.
Discovery passes the already-read stored executions with an explicitly requested
trace. Execution markers use exact historical candle opens and the existing
final-close exit rule; selecting a trade from that same experiment preserves its
trace without another build request. Signals use directional arrows and unselected
executions use neutral circles; only the selected trade displays execution time/price
labels, avoiding overlapping labels across the full historical window.
Reject recomputing indicators or executions
in React and reject merging historical pages with live candles. This replaces
the single-live-candle state and duplicated execution-marker mapping; no new files,
dependencies, public endpoints, configuration, migrations, or design tokens are added.

**Partial chart validation evidence (reported, not rerun here):** At exact chart
head `1f308348e5bd4fe3a8433fe7037adc12c81c2785`, all four local
history requests (BTCUSDT 5m/15m, ETHUSDT 1h/4h) returned HTTP 200
with 20 unique closed rows apiece. During the 03:17–03:20 UTC 2026-12-12
controlled run, only the isolated chart API was stopped at 03:17 UTC and
restored; the web and DB containers' `StartedAt` timestamps were unchanged.
The same Chrome page showed stale candles, then automatically reconnected without
reload. An independent local same-origin WebSocket delivered the finalized
BTCUSDT 5m candle opened at 03:15 UTC with close 47,416, which Chrome displayed
after recovery; all four charts showed live state. Exact old head CI run
https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/48864612807
passed all seven checks. This does not validate the later docs-only commit,
overlay or trade-marker behavior, or full task 3.3 completion.

**Partial trade-selection approval (2026-12-12, 12:24 ICT):** Khoa approved
only the two selected-trade/Realtime preview states recorded in
`docs/design/approvals.md` and the captured PNGs there. Reuse
`web/src/components/Discovery.tsx` for stored experiment/trade details,
`web/src/App.tsx` for selection across views, and
`web/src/components/ChartPanel.tsx` for context-scoped candle/series
lifecycle. Extend the existing read-only `web/server.mjs` proxy allowlist
for the backend's already-present experiment trades GET route. Use the
installed Lightweight Charts marker primitive at exact loaded bar opens;
the backtest's final-close exit maps only to the immediately preceding
bar, and missing history withholds the unmatched marker. Reject CSS/SVG
coordinates, which become wrong on resizing or scrolling. The approved
preview's illustrative percent return is replaced with persisted net P/L
because the stored trade contract exposes net P/L, not a trade return;
do not synthesize a metric. No new dependency, backend API, migration,
indicator overlay, or global UI approval is included. Task 3.3 stays
unchecked until its separate overlay scope and required checks complete.

- **Why:** the chart ecosystem and realtime interaction are the frontend’s real job; a
  server-rendered UI would fight the four live charts.
- **Alternatives considered:** HTMX is lighter but weaker for rich chart interactions;
  ECharts is capable but heavier for this scope.
- **Trade-off:** a JavaScript build and a second language in the repository. The boundary is
  explicit and the frontend remains replaceable.

### 12. Observability and CI

**Worker-owned probes (issue #13, approved 2026-12-19):** Reuse `worker.py`'s dispatcher,
lease renewal, signal handling, and existing `/tmp` tmpfs. Add the standard-library
`backend/src/lab/worker_health.py` for readiness evidence and a local Unix socket at
`/tmp/crypto-strategy-lab-worker.sock`, permission 0600, answered by the worker event loop.
Startup rejects a socket owned by a live worker and removes a socket left by a dead owner
before binding; orderly exit removes only the socket inode it created.
Replace the database-only `--check` with readiness and add `--check-live` for liveness;
communication times out after 2 seconds. Database freshness and dispatch/database phase limits
are 20 seconds. Successful claims, completed handlers and successful lease renewals update
database evidence; errors/lost leases fail readiness. Renewal cannot reset the dispatch-phase
clock. Mark process-pool waits and supervised trace computation separately from database work.
Duration-expired candidates awaiting their existing evaluation cleanup remain in the compute
phase after the database marks the run complete; return to the database phase when that wait ends.
Shutdown disables readiness before requesting stop; do not alter candidate draining, trace
deadlines, retries, or queue state. No extra HTTP service, heartbeat table, dependency, migration,
or environment configuration is added. A heartbeat file was rejected because stale files and
process identity require additional coordination. New regression files are
`backend/tests/unit/test_worker_health.py` and
`backend/tests/integration/test_worker_process_health.py`; the foundation probe test now starts
a real worker. Preserve the Compose probe command/interval/timeout and independent API liveness.
The requested `docs/operations/issue-13-tracker.md` records Agent/Human work and evidence without
changing canonical task 3.15 completion criteria.

**Issue #13 follow-up decisions (2026-12-19):** Keep worker health owned by the worker event
loop and report trace-child phases over the existing multiprocessing result pipe. The child
reports database work while opening/reading/staging PostgreSQL data and compute while replaying
and serializing; the parent updates readiness phase from those bounded messages while retaining
the existing trace deadline and lease supervision. A heartbeat-only or always-compute trace
classification was rejected because each can hide a database stall or misclassify legitimate
long replay work.

If shutdown arrives during `claim_next`, cancel the in-flight await so its queue transaction
rolls back. If the database claim committed before cancellation took effect and the job is
returned, preserve existing job drain, fencing, and retry behavior; do not start a different
claim. This preserves atomic queue ownership rather than adding an out-of-transaction release
operation.

Retain the JSON log envelope and allow only `worker_id`, `job_class`, and `run_id` as additional
fields where available. Search jobs carry their run ID; trace events omit it and use job and
experiment correlation. Configure the trace child logger and context. Never serialize arbitrary
logging extras, job payloads, credentials, or raw DSNs.

Do not package the lazy FinBERT adapter or claim runtime classification is available: no
production caller invokes `SentimentService` or instantiates an analyzer, so dependencies alone
would not provide demo inference. Revisit packaging only with an approved production
classification caller, model license, pinned runtime, and model artifact/footprint proposal.

Keep operational exposition limited to the already measured PostgreSQL queue/job metrics.
Defer candle ingestion/reconnect/gap, experiment-duration, news/sentiment, and WebSocket-client
metrics until their ownership, labels, and storage/exposition boundary are separately approved;
do not add a monitoring stack, worker endpoint, or persistence for counters in this task.

Rollback rehearsal is authorized only in a uniquely named disposable Compose project/database.
Capture and restore a backup, rehearse code/schema recovery against migration head
`0010_news_sentiment`, and verify seeded queue/sentiment data there. Never downgrade or delete
the existing named volume; retain the disposable-only boundary in the runbook.

**Trace queue telemetry (issue #13, approved 2026-12-19):** Reuse
`backend/src/lab/search/queue.py`'s `QueueMetrics` snapshot and
`backend/src/lab/metrics.py`'s existing exposition. Include `trace_jobs` alongside
search `jobs` in the same read-only repeatable-read transaction, without changing
either queue's ownership, scheduling, or persistence lifecycle. Reuse the existing
trace experiment fixture helper for the new PostgreSQL regression suite in
`backend/tests/integration/test_queue_metrics.py`. Counts and recorded attempts use
the persisted state; ready age includes only queued jobs whose `run_after` is due
and uses original `created_at`. Trace available and handled unavailable outcomes
map to `success`; failed jobs, including deadlines and exhausted retries, map to
`infrastructure_failure`. Trace candidate failures remain zero. Histograms use
`completed_at - started_at` for the final recorded attempt and require both
timestamps. Preflight `trace_limit_exceeded` results never contribute durations,
including reused records with stale timestamps. Metrics describe retained rows;
regeneration can reset attempts and remove terminal observations. Preserve all
existing names, labels, buckets, and database-error 503 behavior. Separate trace
metrics or lifetime history storage were rejected as unnecessary API/schema
expansion. No dependency, migration, public API, or lifecycle change is added;
no implementation is deleted.

Structured logs use Python logging with JSON formatting and request, job, run, and experiment
IDs. Current Prometheus exposition covers measured retained queue/job depth, ready age, attempts,
terminal job duration, and candidate/infrastructure failures. Candle ingestion, reconnects,
gaps filled, experiment duration, news failures, sentiment failures, and WebSocket client counts
remain deferred until ownership, labels, and an exposition boundary are approved. Search-run
status, candidates tested, and the current top strategy per context are exposed through the
status API and dashboard. Health and readiness endpoints are separate.

The existing Make targets are the local and workflow verification interface. One `CI`
workflow runs seven independent Ubuntu 24.04 jobs (`spec`, `lint`, `unit`, `integration`,
`build`, `web`, and `docs`) on pull requests and pushes to `main`; the externally visible
check names are `CI / spec`, `CI / lint`, `CI / unit`, `CI / integration`, `CI / build`,
`CI / web`, and `CI / docs`. Each invokes the corresponding Make targets. The lint job
also runs `make security`, which scans the lockfiles and checked-out files for secrets and
fixable high/critical vulnerabilities, including development dependencies. Local Trivy
uses a pinned container image; CI calls the same command and caches only its vulnerability
database. Ruff, Import Linter, and mypy cache files are placed in the validator's writable
temporary filesystem rather than the runner-owned source mount. OpenSpec validation
installs the same pinned CLI version used by this project.

The workflow grants only `contents: read`, disables persisted checkout credentials, pins
actions to full commit SHAs, gives Compose disposable test-only database passwords, and
cancels superseded runs for the same pull request. Jobs run independently to provide
parallel feedback; no project dependency trees or Docker layers are cached. The only
reusable caches are the npm registry cache and Trivy vulnerability database. Branch
protection and required-check settings remain repository-level controls and are not
changed by this workflow.

- **Reuse inventory:** `Makefile`, pinned Dockerfiles, `backend/uv.lock`,
  `web/package-lock.json`, the installed OpenSpec CLI version, and the existing local
  validation targets.
- **Chosen approach:** keep one workflow and seven stable named jobs so OpenSpec's task
  requirements can point to distinct checks; use full-SHA-pinned actions and read-only
  workflow permissions; route local and CI security scans through the same `make security`
  target.
- **Alternative rejected:** one serial job would make independent failures wait for
  unrelated checks and would not provide the separately named gates required by tasks
  2.1-2.3. Caching installed dependencies or Docker layers is unnecessary for this small
  pinned project and would widen cache reuse without a demonstrated need.
- **New files:** `.github/workflows/ci.yml` and `trivy.yaml`. The Makefile gains the
  `security` and complete `validate` steps. No application dependency, API, or schema is
  added; no existing implementation is deleted.
- **Verification:** OpenSpec, formatting/lint/import boundaries, static types, security,
  unit and PostgreSQL integration tests, image builds, web health/HTTP smoke, and Markdown
  links. The Actions run URLs are recorded in the linked issue when these checks pass.

## Domain Events

The realtime path uses in-process events, cross-process work uses the job queue, and
UI-visible state changes use Postgres `NOTIFY` so `api` can fan out over WebSocket.
An in-memory event dispatcher connects handlers only within its owning process;
executor results return to the parent before persistence and publication. The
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
- `strategy_definitions(strategy_id, version, strategy_type, name, category, params_schema,
  parameters, created_at)` with primary key `(strategy_id, version)`, unique `(name, version)`,
  object-valued JSON schema/parameters, and append-only rows. An idempotent Compose bootstrap job
  creates or reconciles the migrator and runtime roles before Alembic on both new and existing local
  volumes; it preserves stored data, transfers the existing Alembic ledger to the migrator, and
  revokes runtime schema creation. The local migrator role owns schema objects; the runtime role has
  SELECT/INSERT only for strategy definitions and cannot change schema objects.
- `experiments(id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
  strategy_definition_id, combination, fees_bps, slippage_bps, seed, engine_version,
  code_revision, status, metrics, created_at, completed_at)`.
- `trades(experiment_id, seq, side, entry_time, entry_price, exit_time, exit_price,
  quantity, pnl, fees, exit_reason)`.

Task 3.7 records `strategy_version` alongside `strategy_definition_id` in experiments so
the pair references the immutable definition version; the original table sketch omitted
the version despite the reproducibility requirement. The `combination` JSON records the
definition parameters and explicit initial equity (the latter is required to reproduce
quote-currency results). `code_revision` is the SHA-256 of packaged Python source paths
and contents, since runtime images do not contain a Git checkout. Each rerun inserts a
new experiment with the exact candle-content hash; experiments and trades commit in one
transaction. The existing strategy resolver, market history repository, and FastAPI
process are reused. No new dependency or service is introduced.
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
- `sentiment_results(news_id, label, score, confidence, model_version, score_mapping_version, created_at)`.
- `sentiment_snapshots(coin, window_start, window_end, score, label, positive_count,
  neutral_count, negative_count, distribution, generated_at)`.

Times are UTC. Candle open times are the identity. Prices and volumes use `numeric` in
Postgres and Python `float` in the engine for the MVP; metric tests use an epsilon tolerance.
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
- `GET /api/news?coin=&limit=&window=`
- `GET /api/sentiment?coin=&window=`
- `GET /api/sentiment/distribution?coin=&window=`
- `GET /healthz`, `GET /readyz`

WebSocket `/ws` supports live candles. A subscription command is
`{"action":"subscribe","topic":"candle","symbol":"BTCUSDT","timeframe":"5m"}`.
Clients use the same fields with `"action":"unsubscribe"` to end delivery for a context.
Acknowledgments use `type` values `subscribed` and `unsubscribed`. Candle events use
`{"type":"candle","candle":{...}}` with the historical candle fields. Invalid commands and
symbol update failures include `code`, `message`, and `details`. Symbol failures identify the
affected symbol in `details` and use the `feed_error` type. Slow clients can skip intermediate
candles. If a buffer cannot accept a final update, the server closes with code 1013 so the client
can refetch history and reconnect. Leaderboard, search-progress, and news/sentiment topics follow
their owning tasks. There is no authentication in this change.

## New Dependencies

| Dependency | Justification |
|---|---|
| `fastapi`, `uvicorn` | HTTP/WebSocket API and server; validation stays at the boundary |
| `httpx`, `websockets` | Async Binance/RSS HTTP and exchange WebSocket transport |
| `sqlalchemy`, `psycopg` | Persistence and async PostgreSQL connections |
| `alembic` | Versioned database migrations, replacing the planned Goose tool |
| `feedparser` | RSS parsing behind NewsProvider |
| `transformers`, `torch` | Pretrained financial sentiment inference |
| `prometheus-client` | Existing observability requirements |
| `pytest`, `pytest-asyncio` | Unit and async tests; integration uses real Compose Postgres |
| `ruff`, `mypy`, `import-linter` | Lint, typing, and module boundary verification |
| `react`, `react-dom`, `typescript`, `vite` | Dashboard build |
| `lightweight-charts` | Candlestick and overlay rendering |
| `tailwindcss`, `lucide-react` | Token-based styling and SVG icons |
| shadcn/ui component source and required primitives/helpers | Copy only components used by the approved UI; record their actual direct dependencies when scaffolded |

This is a planned inventory, not an installed or pinned manifest. asyncio,
concurrent.futures, and logging are standard-library modules. Use psycopg async
connections rather than blocking psycopg2 inside async handlers; each concurrent task
owns its SQLAlchemy session. SQLModel, ccxt, SciPy, Optuna, Celery, Redis, and Kafka
are not selected for the MVP.

Verify Python/package compatibility and Linux wheels together before pinning.
pandas-ta and PyTorch bring numerical dependencies; compiler-free installation on every
platform is not guaranteed. Record model revision, package licenses, attribution, and
actual Docker setup commands during implementation.

## New Files

The change creates the module, the package tree above, SQL migrations, CI workflows, the
React dashboard, and the operational files (`Dockerfile`, `docker-compose.yml`, `.env.example`,
`README.md`, `docs/adr/`). Entrypoints are `backend/src/lab/api.py`,
`backend/src/lab/worker.py`, `migrations/`, `web/`, and `.github/workflows/`.
No prior capability implementation is replaced; PR2 adds only the minimal runtime
scaffold. This specification supersedes the
earlier draft's proposed Go module/binary, Goose/depguard tooling, and custom-trained
sentiment design; none of those are part of the active architecture. Generated skills are
left unchanged.

## Risks / Trade-offs

- **Live Binance only** → a network or exchange outage breaks the demo. Mitigation:
  reconnect/backfill, visible stale states, and a replay adapter used by deterministic
  tests. The demo remains live by choice.
- **Long/short without funding or liquidation** → short results are optimistic. Mitigation:
  record the simplification in an ADR and keep the execution model configurable.
- **Pretrained sentiment** → CPU/memory cost, model availability, and crypto-domain
  accuracy are unverified. Mitigation: pinned artifacts, bounded inference, failure
  isolation, and label/score fixtures; do not disguise inference failure as neutral.
- **4-6 week scope** → the MVP is large. Mitigation: walking skeleton first, no optional
  extensions, and a strict phase order.
- **Single ingester in `api`** → no high availability. Mitigation: one instance for the
  demo; an advisory-lock leader election is the documented path if scaled.
- **Postgres queue contention** → workers can contend on jobs. Mitigation: partial indexes,
  short transactions, bounded worker count, and queue-depth metrics.
- **Float precision** → metrics may differ at the last decimal. Mitigation: epsilon-based
  tests and documented rounding; decimal arithmetic is a contained future change.
- **Slow WebSocket clients** → unbounded buffers can grow memory. Mitigation: per-client
  bounded queues with conflation/drop and a heartbeat.

## Migration Plan

This is a new deployment, so there is no data migration. The implementation order is:

1. Module, configuration, Postgres, migrations, CI, and Compose.
2. Market data ingestion and one live chart (walking skeleton).
3. Strategy contract, registry, built-ins, and composite policies.
4. Backtest engine, evaluator, and experiment ledger.
5. Durable queue, search orchestrator, leaderboard, and progress events.
6. RSS pipeline, pretrained sentiment adapter, and sentiment strategy.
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
  trade selection and chart highlight, news sentiment filter with counts and percentages,
  adding the sentiment strategy, and rerunning the loop.
- **UI design pack:** `docs/design/mockups/` (product mockup, component/state sheet,
  tokens, screenshots, review, requirements trace, implementation handoff) and the approval
  record in `docs/design/approvals.md`.

## Decision Gates

Python/FastAPI was approved on 2026-11-29. The repository owner approved force-closing
any open backtest position at the final candle close, with exit fees/slippage applied and
the result counted as a closed trade, on 2026-11-30. Vite, the approved UI, random-only
MVP search, durable jobs, and the sentiment strategy remain in scope.

Volume is nullable end-to-end: missing source volume remains null, and an aggregate's
volume is null if any source candle in its interval has null volume. OHLC values remain
required. This resolves the `Missing volume contract` gate in
`docs/architecture/decision-gates.md`.

Historical candle queries include both the `start` and `end` candle open times. If any
expected candle in the valid range is absent, the query fails without returning partial
data.

No unresolved decision blocks the repository scaffold and harness in PR2: that work is
limited to the already selected stack and module boundaries and does not implement
capability-specific semantics. Decisions listed in
[`docs/architecture/decision-gates.md`](../../../../docs/architecture/decision-gates.md)
must be resolved at their stated gates before the affected capability is implemented.
Package compatibility and Linux wheel availability are validation inputs for dependency
selection during bootstrap, not approval to install dependencies in this change. The
course brief is available at `docs/proposal/Crypto Strategy Lab – Reference.pdf`; the
configured external `../sources` directory is unavailable in this checkout, so traceability
uses the repository copy and records the course brief's explicit MVP scope.

## Issue #13 Operations implementation notes

PR implementation reuses the scaffold's FastAPI process and database readiness routes, worker role, Docker Compose health checks, and existing Make commands. The API emits JSON request completion logs with a validated or generated request ID, method, route template, status, and duration; query strings and request bodies are excluded. Worker logs carry job IDs, and candidate completion logs carry job and experiment IDs. The API Compose health check uses `/readyz`; `/healthz` remains process liveness. `/metrics` reports PostgreSQL queue depth, ready-job age, attempts, terminal execution durations, and separate candidate-outcome and infrastructure-failure counts using bounded labels. It returns 503 rather than placeholder zeros when PostgreSQL is unavailable. The worker health check remains a PostgreSQL connectivity probe. Azure deployment remains behind the existing topology decision gate.
