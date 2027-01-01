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

## V2.8 proposed security scenarios (none verified on current main)

This is an additional owner-approved design axis, not an amendment to the course's seven quality drivers or a public-release claim. [Threat model and detailed negative matrix](security-v2-8.md) name the boundaries; the numeric limits below are review settings, **not** measured capacity.

| Stimulus | Observable target | Review gate |
| --- | --- | --- |
| Two researchers request the same market context with distinct private experiments | Each visible/shadow leaderboard, rank hint, revision, count and nested result read contains only that authenticated owner's rows; cross-owner guesses are indistinguishable from missing IDs. | Two-user API/WS/PG integration and projector replay/rollback, including legacy quarantine. |
| Duplicate concurrent search submission, changed request under same key, worker crash | Same owner+key+payload returns one durable run/job; changed payload conflicts, other owner has independent keyspace; no phantom receipt/job. | PostgreSQL transactional and fault-injection tests, admission/rate-burst bounds. |
| Stolen/expired/malformed token, forged service role or reused WS ticket | Unauthorized request is denied before data read/subscribe; no bearer token, ticket or research PII in events, logs or URLs. | OIDC/JWKS, origin, socket lifecycle, redaction and role-grant negative tests. |
| One researcher exhausts admitted slots while another submits | Existing global window stays bounded; per-user ceilings and fair dispatch prevent permanent starvation without silently dropping accepted jobs. | Workload trial with owner IDs, queue age and explicit rejection/retry accounting; #82 measurements remain separate. |
| Unowned historical result and owner-scoped migration are replayed/rolled back | Old hashes/trades/strategy versions remain intact under quarantine; no first-login claim, false event or cross-user rank; previous private read path still works. | Count/hash/parity before/after, restricted attribution audit and rollback drill. |
| Multi-user deployment requested while issuer, private network or #48 live evidence is missing | Public exposure remains disabled; local loopback demo still works. | #48 deployment/security review plus deny-by-default smoke, not a CI-only checkbox. |
