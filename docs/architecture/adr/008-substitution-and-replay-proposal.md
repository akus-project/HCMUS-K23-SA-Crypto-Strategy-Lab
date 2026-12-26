# ADR-008 (proposed): stable substitution and bounded parallel research

**Status:** target decision for review; *not implemented*. Extends [ADR-003](003-ports-and-registry.md) and [ADR-006](006-backtest-execution.md), subject to an approved OpenSpec change. [Proposal](../refinement-proposal.md) and [acceptance evidence](../refinement-verification.md) separate target from `main` at `7c1ce3d`. The [course §40 questions](../../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) demand local strategy/generator/provider changes and reproducible ranking, not user-supplied Python plugins.

## Reuse inventory and gap

Reuse [`strategy.registry`](../../../backend/src/lab/strategy/registry.py), [immutable definitions](../../../backend/src/lab/strategy/definitions.py), [resolution](../../../backend/src/lab/strategy/resolution.py), [`search.service.CandidateSource`](../../../backend/src/lab/search/service.py), [PostgreSQL leases](../../../backend/src/lab/search/queue.py), [experiment ledger](../../../backend/src/lab/backtest/experiments.py), [normalized candle](../../../backend/src/lab/market/models.py), [news ports](../../../backend/src/lab/news/ports.py) and existing [Import Linter contracts](../../../backend/pyproject.toml). Their existing tests are a starting point, not proof of the new topology. Current [`backtest.indicators._keys`](../../../backend/src/lab/backtest/indicators.py) branches on concrete built-ins; [durable `candidate_at`](../../../backend/src/lab/search/orchestration.py) constructs random directly. The current run carries one `current_candidate_index`, and its result transaction refreshes the leaderboard: this is **serial within a run**, even with multiple workers across runs. Its current `max_no_improvement` and pause semantics need deliberate translation; do not claim parallelism merely from the pool size.

## Chosen contracts

| Contract / owner | Stable input and output | Reject or preserve |
| --- | --- | --- |
| Registered strategy, owned by strategy package | `strategy_type` + immutable definition ID/version + validated parameter schema; pure `analyze(context)`; optional declared indicator inputs `(key, parameters, warmup)` and time-safe context. A registered indicator provider computes only through the current candle prefix. | Unknown key/parameter/warmup fails before candidate execution; a strategy that uses no precomputation declares none. MACD golden signal plus composite/trace readback proves the path; optional overlay requires separate UI approval. No runtime code upload. |
| Provider adapter, owned at market/news boundary | Source payload → validated UTC normalized `Candle` (nullable volume, final/open status) or immutable article with published and first-seen times. | Reject unsupported timestamp units/invalid OHLC/finality; never leak provider DTO into engine/browser. Second **recorded format** proves change locality, not a live integration. |
| Indexed candidate source, owned by search orchestrator | `candidate_at(index, seed, immutable eligible definition versions, algorithm_id/version, cursor_version)` produces deterministic candidate or exhaustion; `(run_id,index)` gives idempotent identity. Cursor is bounded and serializable if an algorithm cannot seek. | Unknown algorithm/version, changed definition set or cursor encoding fails visibly on resume. Keep same candidate → same engine/evaluator/ranker; no implicit fallback to random. Run-level source is frozen before first reservation. |
| Sentiment analyzer and optional strategy input, owned by news/model and strategy seams | Pinned analyzer/model and mapping versions → immutable classification; optional point-in-time snapshot `(as_of,window,input_hash)` passed as declared strategy context. | At decision time `T`, only `published_at > T-W`, `published_at <= T`, `crawled_at <= T`; a classification available later cannot backfill an earlier simulation. Missing/unclassified → explicit no-input/HOLD policy agreed in spec, never neutral by default. |

Use **one deployed strategy registry and one versioned generator registry**, not a generic plugin marketplace. Add a failing architecture guard where it demonstrates the actual boundary: strategy domain must not import API, SQL, provider or worker; pure evaluation must not import a generator; provider formats stay in adapters; ranker must not import Redis. Test forbidden imports/cycles with a deliberately violating fixture and show a passing source tree. Do not blanket-ban existing legitimate persistence orchestration. A new public registration API, DB column or import rule is a later approved implementation decision, not an effect of this ADR.

## Parallel search and stop semantics: explicit target change

```mermaid
stateDiagram-v2
  [*] --> Queued
  Queued --> Running: accept pinned run + seed
  Running --> Running: reserve indices up to W; evaluate in parallel
  Running --> Pausing: pause requested; stop refill
  Pausing --> Paused: drain or fence admitted indices
  Paused --> Running: resume same algorithm + cursor
  Running --> Stopping: bound, exhaustion or duration observed
  Stopping --> Completed: terminal watermark + remaining work fenced
  Running --> Failed: unrecoverable identity/data mismatch
  Pausing --> Failed: unrecoverable identity/data mismatch
```

**Reservation:** one coordinator locks the run, maintains at most `W=4` **outstanding** indices for that run in the *demonstration profile* and at most `G=8` active evaluation slots globally (configurations subject to later approval), inserts unique `(run_id,index)` jobs and advances `next_reserved_index` atomically. Worker leases are independently fenced. Three-worker trials with two runs and fair dispatch test real overlap; no one run may occupy all global capacity. `max_candidates` bounds *cumulative admitted* indices; separate counters report attempted, evaluated, accepted, rejected and in-flight work. Do not preload unbounded candidates or count generation as backtesting.

**Deterministic acceptance:** evaluated outcome is staged durably by index, including failure/no-score; the coordinator commits accepted experiment/progress in strictly contiguous index order and refills as slots free. `tested`, best and no-improvement update only on accepted indices; ties use existing ranking rules, independent of worker finish order. When ordered stop rule trips at index `k`, higher speculative outcomes and unstarted jobs are fenced/cancelled, not ranked, not counted and not emitted as `ResultCommitted`. This costs at most `W-1` wasted evaluations per stop; preserve provenance for diagnostic discard counts without turning them into leaderboard entries. A failed candidate consumes one index and has the existing explicit failure outcome; an infrastructure retry does not. A run can be `completed` only once all indices through the stop watermark have terminal outcomes.

**Pause and time:** pause stops new reservations immediately; drain already admitted work into ordered acceptance or fence it with explicit retry-on-resume behavior. Never declare `paused` while the old owner can commit after resume. Propose to freeze a run's elapsed active time on pause, persist admission/deadline decision and reject late completions past the recorded cutoff; preserve current bound semantics where possible, and explicitly revise the search spec for any different timeout behavior before coding. `max_no_improvement` and index/seed are deterministic; wall-clock duration is *not* deterministic across reruns, so persist observed cutoff and distinguish replay of accepted results from replay of scheduling timing. Mid-window crash reconstructs reservation/acceptance watermarks from PostgreSQL; no unbounded full sequence regeneration.

**Replay:** pin symbol/timeframe/UTC range, ordered final candle hash, full child definition IDs/versions, composite policy, algorithm ID/version/seed/cursor, costs/capital, engine version and packaged source digest. For a sentiment-enabled run also pin as-of snapshot hash and analyzer/mapping versions. A changed dataset fails resume (`dataset_changed`), never substitutes fresh candles; historical result retrieval remains immutable. Same inputs reproduce trades/metrics within the existing numeric regime; compare a separate code build only after explicitly declaring an engine-version change.

## Alternative and cost record

| Alternative | Trade-off and decision |
| --- | --- |
| Current single in-flight candidate | Easy ordered stop and rollback; fails the chosen parallel/refill demonstration under a single expensive search. Keep as safe rollback path until versioned runs can be drained. |
| Opportunistic parallel commits as workers finish | Maximizes throughput but changes seeded search winner/stop result with scheduler timing; **reject**. |
| Arbitrary installed/untrusted plugin modules | Hot-loaded extension but unauditable sandbox/version/replay and security; **reject**. Explicit redeploy is enough. |
| Whole-dataset cache in Redis | Adds shared invalidation and memory pressure; **reject** for target. Bounded per-process dataset reuse keyed by verified hash can be benchmarked independently. |
| Replace float engine with Decimal now | Improves arithmetic explainability but changes historical rankings, costs and traces; **defer** behind golden error analysis and new engine version, not a hidden parallel-search change. |

**Migration/rollback:** add nullable algorithm and parallel metadata behind forward-compatible reads *in a later approved migration*; legacy runs remain serial and continue with random. Launch new versioned runs only after schema/guard tests, drain/fence in-flight indices before rollback, disable new admissions, let committed old-version results finish through their own path, and preserve their versioned replay. Remove old serial writes only after restart/replay evidence; no dual engine accounting. This ADR authorizes **no** schema, runtime dependency, public API or generated file.
