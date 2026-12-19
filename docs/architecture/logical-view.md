# C4 level 2 — logical containers

**Purpose:** show the chosen runtime split and communication boundaries. This is not an Azure deployment claim. Source: [active design decisions 1, 3, 4, 8, 10, 11](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md).

The container view separates the browser, API, worker, PostgreSQL, and external providers. The original Mermaid block below retains protocol labels.

![Proposed dashboard, API, worker, and PostgreSQL containers](../artifacts/archify/structure/logical-view.png)

[Explore logical view](../artifacts/archify/structure/logical-view.html) | [Archify source](../artifacts/archify/structure/logical-view.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  User["Dashboard user"] -->|"Browser interaction"| Web["React / TypeScript dashboard\nVite, Lightweight Charts"]
  subgraph Lab["Crypto Strategy Lab"]
    Web -->|"REST commands and reads; one WebSocket subscription"| API["Python FastAPI / Uvicorn API\nHTTP, WebSocket, live ingestion"]
    API -->|"SQL writes/reads, jobs, LISTEN"| DB[("PostgreSQL\nState, job queue, read models")]
    Worker["Python worker\nSearch, backtests, ranking, news, inference"] -->|"SQL claims, results, NOTIFY"| DB
  end
  API -->|"Historical HTTP; live WebSocket"| Binance["Binance"]
  Worker -->|"HTTP RSS fetch"| RSS["Configured feed"]
```

</details>

The API and worker are separate processes of **one Python package**, not independent services. PostgreSQL is the durable handoff; transient `LISTEN/NOTIFY` signals API fan-out, and reconnecting clients refetch state. The API alone writes live candles. CPU-heavy backtests use a bounded process pool in the worker. Runtime sentiment inference is deferred: no production caller invokes the analyzer, and no inference capacity is packaged or claimed. FastAPI and SQLAlchemy stay at adapter boundaries. Static web asset hosting and Azure placement are not selected. References: [market](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [UI approval](../design/approvals.md).
