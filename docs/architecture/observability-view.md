# Observability view

**Scope:** proposed signals and diagnosis paths from [active design decision 12](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md). No instrumentation, dashboard or alert is implemented.

The experiment flow identifies the run, job, and result records whose IDs must connect logs and metrics.

![Proposed data flow experiments diagram](../artifacts/archify/data/data-flow-experiments.png)

[Editable Archify source](../artifacts/archify/data/data-flow-experiments.json) | [Interactive view](../artifacts/archify/data/data-flow-experiments.html)

| Question | Planned signal | How to diagnose |
|---|---|---|
| Is market data current? | Last candle age, ingest latency, reconnect/gap counters, per-symbol status | Compare source close time, stored candle and subscriber update; follow reconnect and backfill logs |
| Is search making progress? | Run state, tested/failure counts, current candidate, queue depth/age | Correlate run ID with claimed jobs, retries, worker capacity and failed candidates |
| Are backtests slow or wrong? | Experiment duration and job duration; dataset/strategy/engine IDs | Replay stored inputs and compare golden trades and metrics |
| Is news isolated? | Fetch failures, inference failures, unclassified item count | Trace item ID through provider, normalization, model revision and snapshot |
| Are clients falling behind? | Connected WebSocket clients, dropped/conflated updates | Inspect client reconnect/refetch and stale state |

Python structured JSON logs carry request, run, job and experiment IDs. Prometheus metrics and `/healthz` and `/readyz` are planned. `LISTEN/NOTIFY` provides change hints, not durable tracing. The status API/UI should expose search progress and top strategy per context. No tracing backend, alert threshold, retention policy or operational SLO is selected; the 5-second candle requirement is a spec target, not measured telemetry. Sources: [market](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [news](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md).
