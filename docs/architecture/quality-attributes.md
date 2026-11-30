# Quality attributes

**Scope:** proposed, falsifiable scenarios from the [course brief](../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) and [active design](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md). No measurement or CI result exists. Targets below come from specs or the design; missing targets are explicit.

The capacity view shows where the quality scenarios need bounded work and observation. The numbers in the table are requirements or proposed checks, not measurements.

![Proposed scalability view diagram](../artifacts/archify/operations/scalability-view.png)

[Editable Archify source](../artifacts/archify/operations/scalability-view.json) | [Interactive view](../artifacts/archify/operations/scalability-view.html)

| Attribute and stimulus | Expected response | Proposed verification and evidence | Trade-off |
|---|---|---|---|
| Modifiability: add a strategy such as MACD | Register a new strategy without editing backtest, search, leaderboard, or dashboard logic | Import Linter and pytest contract test; changed-file review | Explicit startup registration requires deployment/restart |
| Provider independence: replace Binance adapter | Normalized candles reach the same consumers; frontend contract stays stable | Replay/adapter contract tests | Adapter translation and pagination work |
| Realtime: source closes a subscribed candle | Publish final candle within **5 s under normal operation** | Timestamped integration run with source event and client receipt | One API ingester limits high availability |
| Reliability: Binance disconnects for three minutes | Reconnect, backfill gaps, avoid duplicate final candle updates; other symbols continue | Disconnect/replay integration test and gap log | Backfill needs source availability |
| Search: candidate fails or run pauses | Failure counted; run continues if possible; resume avoids retesting and preserves stop progress | Persistent queue integration test across restart | Database coordination adds latency |
| Isolation: news or model unavailable | Market charts and backtests continue; failed news item is retained unclassified | Failure injection integration test | Separate capacity for model inference |
| Reproducibility: same inputs rerun | Identical trades and metrics; changed candles have a new hash | Golden backtest and stored-input replay | Requires immutable versions and complete input snapshot |
| Capacity: workload grows | Bound process pool, in-flight jobs, and client buffers | Queue-depth, CPU, memory and latency smoke test; **no approved throughput target** | PostgreSQL and serialization may bottleneck |
| Observability: search slows or fails | Expose run state, tested/failure counts, job duration and correlation IDs | Read status/metrics and inspect logs during injected failure | Instrumentation and retention cost |

**When to use these scenarios:** before claiming a task done or a scaling property. The planned CI job names in issue #1 are targets, not existing checks. The active [OpenSpec change](../../openspec/changes/bootstrap-crypto-strategy-lab/) lacks `tasks.md`, and this checkout lacks CI. Local Ubuntu/Docker checks and required Actions results are both needed by `AGENTS.md`. No performance result is inferred from a diagram.
