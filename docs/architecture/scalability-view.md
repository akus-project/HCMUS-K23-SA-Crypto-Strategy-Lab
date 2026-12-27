# Scalability view

**Status:** design reasoning, not a capacity claim. [Bounded pre-V2 recorded-source trials](../operations/pre-v2-benchmark.md) measured completed and censored workloads; they do not establish general scaling. Source: [course brief](../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) section 43 and [archived design decision 8](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md).

The capacity view identifies the points where work and client updates must remain bounded.

![Proposed capacity limits across API, workers, and clients](../artifacts/archify/operations/scalability-view.png)

[Explore scalability view](../artifacts/archify/operations/scalability-view.html) | [Archify source](../artifacts/archify/operations/scalability-view.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  Q[("PostgreSQL durable jobs")] -->|"Lease bounded jobs"| W1["Worker instance / bounded process pool"]
  Q -->|"Lease bounded jobs"| W2["Additional worker when measured"]
  W1 & W2 -->|"Commit results"| R[("Experiments + leaderboard")]
  API["Single demo API / ingester"] -->|"Independent live path"| Charts["WebSocket charts"]
```

</details>

The API event loop does not execute queued CPU backtests or model inference. The worker bounds its process pool; the current durable orchestration schedules one candidate per run and ranks synchronously in the result transaction. Independently bounded inference and parallel per-run acceptance are [V2 proposals](refinement-proposal.md), not present capacity. Shared PostgreSQL coordinates claims, retry and idempotent completion. The one API ingester remains a demo bottleneck. Scaling from 100 to 100,000 candidates is a course scenario, not a demonstrated target: measure CPU, model memory, serialization, queue age, database contention and result writes before changing worker count, batching, cache or partitioning. More workers alone can worsen contention. The separate [evolution roadmap](evolution-roadmap.md) records the Architecture Fit exercise's 100,000-backtests/day profile; candidate count and runs/day are distinct dimensions and neither is a capacity claim. [Search spec](../../openspec/specs/strategy-search/spec.md).
