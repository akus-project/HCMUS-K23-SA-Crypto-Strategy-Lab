# Architecture refinement for the course defense — proposal

**Status:** proposed for review, not an approved replacement for [ADR-001–007](adr/README.md), the [living OpenSpec specifications](../../openspec/specs/), or the [final-project execution plan](../final-project-plan.md). **Evidence baseline:** fetched `origin/main` at `7c1ce3d0921827039a78461e957a137bba2f0b3b`, 2026-12-26. [PR #75](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/pull/75) is separate, open work; its offline fixture evidence is not merged behavior or real inference. Phase 1 changes documentation only. No issue, implementation spec, runtime, dependency, migration, or UI approval changes are made here.

## Architectural thesis

Keep the **Python modular monolith, two runtime roles, and PostgreSQL** for the single-researcher MVP. Make substitution measurable at the *existing* strategy, candidate, and provider seams; keep historical inputs and authoritative job transitions in one database. Separate ephemeral WebSocket hints from accepted durable work. Move CPU-heavy standalone work off the API event loop only after latency tests establish the failure. Do not introduce Redis Streams, an outbox, a new service, or public authentication solely to exhibit a pattern: each adds state, recovery and operating cost. [ADR-008](adr/008-substitution-and-replay-proposal.md) and [ADR-009](adr/009-durable-events-proposal.md) record the alternatives. The [evidence and sequencing sheet](refinement-verification.md) defines how a later issue would falsify the proposal.

This choice responds to the **seven drivers in brief §32**: modifiability, scalability, realtime, reliability, performance, maintainability, observability. Reproducibility (§36 and question 8) and the security boundary are constraints across those drivers, not an invented eighth course driver. The [original PDF](../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf), §§32, 34, 37, 40–45, is authoritative for course scope: Kafka, Redis, CQRS, event sourcing, microservices and dynamic plugins are optional examples (§38), not acceptance requirements. The [final-project plan](../final-project-plan.md) already sets the defense script; this page gives an architecture answer, **not** a second delivery schedule or a new commitment.

### Present, target, and deferred — do not collapse the labels

| Boundary | Present on the base commit | Proposed target for later approval | Deferred / not required for MVP |
| --- | --- | --- | --- |
| Browser and live market | React/Vite, FastAPI REST/WebSocket, API-owned Binance ingestion, normalized `Candle` with `Decimal` OHLCV; closed data persists and clients can refetch. [Market service](../../backend/src/lab/market/service.py), [hub](../../backend/src/lab/platform/market_websocket.py) | Preserve single collector and closed-candle identity; measure close-to-client freshness and reconnect gap closure end to end. | Multi-collector leader election, distributed socket gateways unless one collector/hub fails a measured profile. |
| Strategy and simulation | Startup [registry](../../backend/src/lab/strategy/registry.py), immutable [definitions](../../backend/src/lab/strategy/definitions.py), pure strategies, [engine](../../backend/src/lab/backtest/engine.py), [evaluation](../../backend/src/lab/backtest/evaluation.py). [Indicator snapshots](../../backend/src/lab/backtest/indicators.py) branch on four concrete strategy classes. | Treat indicator requirements as an explicit *opt-in description* owned by a strategy/registry, with a failing unknown-key path rather than silently missing context; test MACD fixture end-to-end before accepting a new extension contract. Preserve plain strategies without precomputation. | Arbitrary code upload, hot-loading, mandatory indicator registry for every strategy. |
| Candidate generation | [In-memory `CandidateSource`](../../backend/src/lab/search/service.py) exists; durable [orchestration](../../backend/src/lab/search/orchestration.py) constructs `RandomCandidateGenerator` directly. | If a second generator is actually required, inject a bounded, versioned, indexed candidate source into the durable path and persist continuation identity; prove same candidate downstream results without changing backtest/ranking. | Genetic/domain-guided implementation without a concrete exercise; silently swapping generator halfway through a run. |
| Jobs, leaderboard and reads | [PostgreSQL queue](../../backend/src/lab/search/queue.py) with leases/retries, committed experiments/trades and ranking; `LISTEN/NOTIFY` is a hint. [Queue metrics](observability-view.md) exist; no broker. | Keep command/claim/commit under PostgreSQL and verify fencing and exact committed-once effects under duplicate delivery. Refetch versioned state after hints, missed notifications and reconnect. | Transactional outbox + Redis Streams/broker unless measured queue/fan-out requirements defeat tuned PostgreSQL. |
| News and ML | Merged [PR #69](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/pull/69) adds periodic RSS collection, a configurable Gemini path and a local-only FinBERT adapter. [ADR-005](adr/005-sentiment.md) and the [news spec](../../openspec/specs/news-sentiment/spec.md) define as-of inputs; local weights/inference are not accepted. | Keep news collection/storage decoupled from classification; record first-seen, canonical URL, analyzer and mapping version, and immutable snapshot hash; bound model capacity away from technical workloads. | Treating Gemini fixture scores or PR #75's offline tests as actual local model acceptance; external inference by default. |
| Security and numerical results | [Single-user, no-auth demo](security-view.md), runtime `lab_app` role and separate migrator; external inputs validated. Market candles use `Decimal`, while [trade simulation](../../backend/src/lab/backtest/engine.py) converts prices to `float`; [dataset hash](../../backend/src/lab/backtest/experiments.py) is based on serialized original candle values. | Freeze numeric rules and tolerances with independent golden calculations first; compare any proposed decimal/fixed-point migration against stored experiments and ranking before approval. Never mutate old result identity. Keep demo loopback/private; require identity, ownership, TLS, CSRF/CORS, rate and secret boundaries *before* a public or multi-user product is approved. | Mandatory precision rewrite or Supabase/user authentication for this course MVP. |

The present architecture is already more than a scaffold: do not overwrite its accepted [two-role decision](adr/001-python-two-roles.md), [durable queue](adr/002-postgres-queue.md), [ports and registry](adr/003-ports-and-registry.md), [market recovery](adr/004-market-stream.md), [simulation rules](adr/006-backtest-execution.md), or [bounded WebSockets](adr/007-websocket-backpressure.md). Some older captions in those views still describe planned state; this proposal's **present** column is verified by cited source *existence*, not by a new deployment test.

## Target boundaries and ownership

```mermaid
flowchart LR
  Exchange["Binance (untrusted)"] --> MA["Market adapter / normalization"]
  Feed["RSS (untrusted)"] --> NA["News adapter / normalization"]
  Browser["Single-researcher browser"] <-->|"REST + bounded WS hints; refetch"| API["FastAPI role"]
  MA --> Ingest["One live ingester / gap recovery"]
  Ingest --> DB[("PostgreSQL: authoritative state and leases")]
  Ingest --> API
  API -->|"validated commands / scoped reads"| DB
  DB -->|"committed claims / inputs"| Worker["Worker: search and bounded execution"]
  Worker --> Core["Pure strategy / combination / simulation / evaluation"]
  Core --> Worker
  Worker -->|"fenced experiment + ranking commit"| DB
  NA --> News["Worker: news collection"]
  News --> DB
  DB -->|"pending items"| Model["Bounded analyzer; local assets subject to approval"]
  Model -->|"versioned scores"| DB
  DB -.->|"NOTIFY after commit = refetch hint only"| API
```

**Diagram is a proposed logical responsibility map, not a deployment diagram or claim that the model is installed.** API, worker and analyzer may share one Python package, but CPU inference must not hold the API loop or consume every backtest slot. PostgreSQL is a shared failure domain: database outage blocks authoritative writes/reads; a UI may display already loaded candles as *stale*, not as fresh or recovered. No diagram arrow authorizes a new external provider call.

| Data or message | Authoritative writer / owner | Consumers and invariant | Failure and recovery |
| --- | --- | --- | --- |
| Closed candles `(symbol, timeframe, open_time)` | Market ingestion through normalized adapter | Chart and backtest use final, ordered UTC candles and an input hash. | Duplicate final updates are idempotent; reconnect detects missing keys and backfills before claiming fresh state. Open-candle pushes are conflatable, final records are not. |
| Definition `(id, version)` and composite children | Strategy definition repository | Resolver freezes exact version/parameters for a run; evaluator sees only supplied context. | New version does not rewrite historical experiment; failed resolution rejects the candidate, not fallback to latest. |
| Search run, candidate index and leased job | Search orchestrator and PostgreSQL | Worker owns one valid lease; generator identity/seed/continuation pinned if future substitution is approved. | Lease expiry permits redelivery; former owner must not commit. Pause/retry/backoff remains database-authoritative. |
| Experiment, trades, metrics and ranked read model | Experiment and leaderboard repositories | One logical candidate result; ranking sort/ties and context match recorded inputs. | Transactional result + rank update or explicit reconciler proof; notification cannot establish durability; rerun compares frozen inputs and output. |
| Article and classification / as-of snapshot | News repository and analyzer-owned versioned classification | First-seen and model/mapping version fix historical availability; missing result remains visibly unclassified. | Provider or model failure preserves existing news and leaves technical charts/backtests operational; retry is idempotent for `(news_id, model_version, mapping_version)`. |

## Lecturer's eight questions: answer and evidence contract

Each answer names what **already exists** and what must be proven or changed in a later issue. The [verification matrix](refinement-verification.md) gives controlled inputs and measurable outcomes; none is claimed passed by this design PR.

| §40 scenario | Architectural answer (present → proposed delta) |
| --- | --- |
| 1. Add MACD | Registry and pure strategy already exist → provide a strategy and schema, plus an indicator description only if MACD needs shared precomputation; `backtest/indicators.py` currently dispatches on concrete types. Demonstrate no edit to simulation, evaluation, ranking or controller; be honest about any trace overlay or UI work. |
| 2. Replace random search | In-memory `CandidateSource` is substitutable; durable `candidate_at` is not → persist algorithm/version/seed/index and inject an indexed source in orchestration; same candidate must produce identical downstream results. |
| 3. Replace Binance | Normalize a second recorded payload into the existing `Candle` and finality contract; do not assert a second live exchange exists. Frontend and simulation remain unchanged if provider data meet ordering/time/volume constraints. |
| 4. 100 → 100,000 backtests | No measured capacity claim; benchmark queue age, CPU/DB contention, input loads, execution latency and fairness for bounded workloads, distinguish daily arrival from burst/one-run serial generation; scale safe worker capacity/tune SQL first. Broker or separate pools only at the [evolution gate](evolution-roadmap.md#decision-gates-at-a-glance). |
| 5. News fails | Existing provider boundaries isolate failures; replay a feed timeout alongside live candle changes and a technical experiment, and prove the News view is honest. No guarantee of database availability. |
| 6. Model changes | Replace analyzer port with a fixed contract fixture, retain labeled score semantics and old model/mapping snapshots; genuine local inference and packaging remain open under [#63](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/63). |
| 7. Binance disconnects | Show stale state, reconnect and bounded backfill, duplicate final-candle suppression, and independent symbol progress. Observe source close → committed key → client finality, not only transport reconnect. |
| 8. Version behind top rank | Follow rank/context → experiment → composite child IDs/versions → dataset hash/range → execution costs, code revision, trades/metrics; changing a definition must not change the earlier result. |

## Comparative inspiration, not imported design

Reviewed the public [comparison repository](https://github.com/PhamVanMinhBinhThuan/crypto-strategy-platform) `main` (Git tree `d6c6d64b1576446dfdb12eca2fb3cee54b64057d`), its [module-boundary ADR](https://github.com/PhamVanMinhBinhThuan/crypto-strategy-platform/blob/main/docs/adr/0002-module-boundaries.md), [PostgreSQL/Redis ownership ADR](https://github.com/PhamVanMinhBinhThuan/crypto-strategy-platform/blob/main/docs/adr/0007-postgresql-redis-ownership.md), [generator ADR](https://github.com/PhamVanMinhBinhThuan/crypto-strategy-platform/blob/main/docs/adr/0010-strategy-generator-contract.md) and [architecture test sources](https://github.com/PhamVanMinhBinhThuan/crypto-strategy-platform/tree/main/architecture-tests/src/test/java/com/cryptostrategy/platform/architecture). It uses a Java module build, architecture tests, PostgreSQL plus Redis Streams/outbox and a separate sentiment app. **Adopt the principle** of executable boundaries and explicit data/continuation ownership; apply them to the existing Python package/Import Linter and pytest. **Defer** its broker/outbox and separately deployed ML until the present queue and local model evidence require them. **Reject** transplanting Java/Spring/Next.js/Supabase auth or its runtime and code into this fixed-stack single-researcher demo. An external README or ADR is evidence of *that project's design*, not proof that the same behavior is verified here.
