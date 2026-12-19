# Observability view

**Scope:** implemented local observability and planned capability signals from [active design decision 12](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md). API and worker liveness/readiness, bounded JSON log fields, and measured PostgreSQL queue/job metrics are implemented locally. Other signal categories, dashboards, and alerts are deferred or unselected.

The experiment flow identifies the run, job, and result records whose IDs must connect logs and metrics.

![Proposed data flow experiments diagram](../artifacts/archify/data/data-flow-experiments.png)

[Editable Archify source](../artifacts/archify/data/data-flow-experiments.json) | [Interactive view](../artifacts/archify/data/data-flow-experiments.html)

| Question | Planned signal | How to diagnose |
|---|---|---|
| Is market data current? | Last candle age, ingest latency, reconnect/gap counters, per-symbol status | Compare source close time, stored candle and subscriber update; follow reconnect and backfill logs |
| Is search making progress? | Run state, tested/failure counts, current candidate; queue depth by class/state, ready-job age, attempts, terminal duration, candidate outcome failures, and infrastructure failures at `/metrics` | Correlate run ID with claimed jobs, retries, worker capacity and failed candidates |
| Are backtests slow or wrong? | Experiment duration and job duration; dataset/strategy/engine IDs | Replay stored inputs and compare golden trades and metrics |
| Is news isolated? | Fetch failures, inference failures, unclassified item count | Trace item ID through provider, normalization, model revision and snapshot |
| Are clients falling behind? | Connected WebSocket clients, dropped/conflated updates | Inspect client reconnect/refetch and stale state |

API request logs contain request ID, method, route template, status code, and duration. Worker logs add only the approved fixed `worker_id`, `job_class`, and `run_id` fields where available; trace-child logs correlate with job/experiment IDs and omit run ID. `/healthz` reports API process liveness and `/readyz` reports API PostgreSQL readiness. Worker liveness/readiness comes from a private socket owned by its event loop and fresh database/lease evidence. `/metrics` reports a repeatable-read snapshot of PostgreSQL queue/job measurements only. Candidate outcome failures are separated from terminal infrastructure/job failures. Metric labels use only the fixed job classes, states, and outcomes; IDs are not labels. If PostgreSQL is unavailable, `/metrics` returns 503 instead of presenting missing measurements as zero. Candle-ingest/reconnect/gap, experiment-duration, news/sentiment, and WebSocket-client metrics are deferred pending a separately approved ownership/exposition design. `LISTEN/NOTIFY` provides change hints, not durable tracing. No tracing backend, alert threshold, retention policy or operational SLO is selected; the 5-second candle requirement is a spec target, not measured telemetry. Sources: [market](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [news](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md).
