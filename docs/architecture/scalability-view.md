# Scalability view

**Status:** design reasoning, no benchmark or capacity claim. Source: [course brief](../../../sources/Crypto Strategy Lab – Đồ án cuối kỳ.pdf) section 43 and [active design decision 8](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md).

**Archify presentation view.** The original diagram source below preserves the detailed labels and paths for requirements review.

![Scalability View Archify diagram](../diagrams/scalability-view.png)

[Explore scalability view](../diagrams/scalability-view.html) | [Archify source](../diagrams/scalability-view.json)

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

The API event loop must not execute CPU backtests or model inference. Each worker limits process pool size and in-flight submissions; inference has separate capacity so RSS work cannot occupy all backtest slots. Shared PostgreSQL coordinates claims, retry and idempotent completion. Indicator reuse can reduce repeated work for the same dataset/parameters. The one API ingester remains a demo bottleneck. Scaling from 100 to 100,000 candidates is a course scenario, not a demonstrated target: first measure CPU, model memory, serialization, queue age, database contention and result writes, then consider worker count, batching, cache or partitioning. More workers alone can worsen contention. The orchestrator must not hold every worker slot while waiting for backtest jobs; the exact scheduler rule remains open. [Search spec](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md).
