# Quality attributes

**Scope:** falsifiable scenarios from the [course brief](../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) and [archived design](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md). [Local recorded-source measurements](../operations/pre-v2-benchmark.md) and [passing seven-job CI](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52126246514) exist; neither proves every scenario below. Targets come from specs or design, not these measurements.

The capacity view shows where quality scenarios need bounded work and observation. Numbers in the table are requirements or proposed checks, not measured guarantees.

![Proposed scalability view diagram](../artifacts/archify/operations/scalability-view.png)

[Editable Archify source](../artifacts/archify/operations/scalability-view.json) | [Interactive view](../artifacts/archify/operations/scalability-view.html)

| Attribute and stimulus | Expected response | Tasks | Proposed verification and evidence | Trade-off |
|---|---|---|---|---|
| Modifiability: add a strategy such as MACD | Register a new strategy without editing backtest, search, leaderboard, or dashboard logic | 3.4-3.5 | Import Linter and pytest contract test; changed-file review | Explicit startup registration requires deployment/restart |
| Provider independence: replace Binance adapter | Normalized candles reach the same consumers; frontend contract stays stable | 3.1-3.2 | Replay/adapter contract tests | Adapter translation and pagination work |
| Realtime: source closes a subscribed candle | Publish final candle within **5 s under normal operation** | 3.2 | Timestamped integration run with source event and client receipt | One API ingester limits high availability |
| Reliability: Binance disconnects for three minutes | Reconnect, backfill gaps, avoid duplicate final candle updates; other symbols continue | 3.2 | Disconnect/replay integration test and gap log | Backfill needs source availability |
| Search: candidate fails or run pauses | Failure counted; run continues if possible; resume avoids retesting and preserves stop progress | 3.9 | Persistent queue integration test across restart | Database coordination adds latency |
| Isolation: news or model unavailable | Market charts and backtests continue; failed news item is retained unclassified | 3.12-3.13 | Failure injection integration test | Separate capacity for model inference |
| Reproducibility: same inputs rerun | Identical trades and metrics; changed candles have a new hash | 3.6-3.7 | Golden backtest and stored-input replay | Requires immutable versions and complete input snapshot |
| Capacity: workload grows | Bound process pool, in-flight jobs, and client buffers | 3.9, 3.15 | Queue-depth, CPU, memory and latency smoke test; **no approved throughput target** | PostgreSQL and serialization may bottleneck |
| Observability: search slows or fails | Expose run state, tested/failure counts, job duration and correlation IDs | 3.9, 3.15 | Read status/metrics and inspect logs during injected failure | Instrumentation and retention cost |

**When to use these scenarios:** before claiming a task done or a scaling property. Task IDs link to the archived bootstrap [`tasks.md`](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/tasks.md); seven `Analyze Code` jobs exist. Local Ubuntu/Docker checks and exact-head Actions results are both needed by `AGENTS.md`. The [issue #64 evidence](defense-evidence.md) labels which scenarios have narrower recorded-source observations; no performance result is inferred from a diagram.
