# Crypto Strategy Lab: product and architecture

This hub is the entry point for reviewing the proposed product and system. Read the diagram first, then follow the view for the behavior or decision you need. The [course brief](proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf), [active OpenSpec change](../openspec/changes/bootstrap-crypto-strategy-lab/), and [UI approval record](design/approvals.md) provide the underlying requirements and decisions.

**Status:** The Python/FastAPI architecture is selected in the active design, and UI mockup v0.2 is approved as the current implementation target (v0.1 is historical). The seven capability specs describe proposed behavior. PR2 supplies a minimal application scaffold, migration framework, and Docker Compose development stack; PR3 adds seven pull-request quality gates. Business capabilities and measured performance are not yet implemented. The architecture diagrams show the intended product system.

## System at a glance

The researcher uses a React dashboard for four independent charts, strategy discovery, backtest inspection, and news. A FastAPI role serves REST and WebSocket traffic and owns the single live Binance ingester. A worker role from the same Python package performs bounded search, backtests, ranking, news collection, and sentiment inference. PostgreSQL stores domain state and durable jobs.

![Proposed dashboard, API, worker, PostgreSQL, and external providers](artifacts/archify/structure/logical-view.png)

[Editable Archify source](artifacts/archify/structure/logical-view.json) · [Interactive view](artifacts/archify/structure/logical-view.html) · [Container explanation](architecture/logical-view.md)

The API normalizes Binance data before it reaches the browser. Workers claim jobs from PostgreSQL and persist results; notifications prompt clients to refetch. [ADR-001](architecture/adr/001-python-two-roles.md), [ADR-002](architecture/adr/002-postgres-queue.md), and [ADR-003](architecture/adr/003-ports-and-registry.md) explain the runtime and module boundaries.

## Read top down

1. [Use cases](design/use-case-diagram.md) and [user flows](design/user-flows.md) explain what the researcher can do; compare them with the [UI v0.2 mockup](design/mockups/crypto-strategy-lab-v0.2.html). The current revision is awaiting approval.
2. [Context](architecture/context-view.md), [containers](architecture/logical-view.md), and [components](architecture/component-view.md) explain actors, runtime roles, and module ownership.
3. [Process](architecture/process-view.md), [data flow](architecture/data-flow.md), and [states](architecture/state-machines.md) follow live data, experiments, jobs, and failure paths.
4. [Domain model](architecture/domain-model.md) and [storage](architecture/storage-view.md) explain records and the proposed logical schema.
5. [Architecture overview](architecture/README.md), [quality attributes](architecture/quality-attributes.md), [operations](architecture/deployment-view.md), [ADRs](architecture/adr/README.md), and the [decision gates](architecture/decision-gates.md) explain trade-offs and open decisions. The proposed [evolutionary roadmap](architecture/evolution-roadmap.md) shows measurable gates from the MVP through performance optimization, distributed processing, and high availability.

## Documentation map

| Concern | Read |
|---|---|
| Product and UI | [Use cases](design/use-case-diagram.md), [user flows](design/user-flows.md), [UI audit](design/ui-audit.md), [mockup](design/mockups/crypto-strategy-lab-v0.2.html), [interaction flows](design/mockups/crypto-strategy-lab-v0.2-flows.html), [UI review](design/mockups/ui-review-v0.2.md), [requirements trace](design/mockups/ui-requirements-trace-v0.2.md), [implementation handoff](design/mockups/implementation-handoff-v0.2.md), [approval](design/approvals.md) |
| System structure | [Architecture overview](architecture/README.md), [context](architecture/context-view.md), [containers](architecture/logical-view.md), [components](architecture/component-view.md), [development](architecture/development-view.md) |
| Behavior and data | [Process](architecture/process-view.md), [states](architecture/state-machines.md), [data flow](architecture/data-flow.md), [domain](architecture/domain-model.md), [storage](architecture/storage-view.md) |
| Operations and quality | [Deployment](architecture/deployment-view.md), [security](architecture/security-view.md), [scalability](architecture/scalability-view.md), [observability](architecture/observability-view.md), [quality attributes](architecture/quality-attributes.md), [evolution roadmap](architecture/evolution-roadmap.md) |
| Decisions and proposal | [ADRs](architecture/adr/README.md), [architecture summary](proposal/proposal_overview_architecture_summary.md), [planned libraries](proposal/frameworks_libraries_suggestion.md) |
| Editable diagrams | [Archify artifact guide](artifacts/archify/README.md) |

## Diagram catalog

Each diagram link opens its PNG. The JSON is the editable Archify source; the same directory also contains an interactive HTML view. The owning Markdown document retains its original Mermaid or PlantUML block for exact paths and relationships.

### Product

| Diagram | Explains | Source |
|---|---|---|
| [Use cases](artifacts/archify/product/use-case-diagram.png) | Researcher actions and product boundary | [JSON](artifacts/archify/product/use-case-diagram.json) |
| [Overall navigation](artifacts/archify/product/user-flows-1.png) | Four workspaces and result inspection | [JSON](artifacts/archify/product/user-flows-1.json) |
| [Realtime charts](artifacts/archify/product/user-flows-2.png) | Chart selection, updates, and recovery | [JSON](artifacts/archify/product/user-flows-2.json) |
| [Strategy setup](artifacts/archify/product/user-flows-3.png) | Composition and bounded search | [JSON](artifacts/archify/product/user-flows-3.json) |
| [Backtest](artifacts/archify/product/user-flows-4.png) | Results and trade inspection | [JSON](artifacts/archify/product/user-flows-4.json) |
| [Leaderboard](artifacts/archify/product/user-flows-5.png) | Context ranking and traceability | [JSON](artifacts/archify/product/user-flows-5.json) |
| [News](artifacts/archify/product/user-flows-6.png) | Articles, sentiment, and unavailable states | [JSON](artifacts/archify/product/user-flows-6.json) |

### System structure

| Diagram | Explains | Source |
|---|---|---|
| [System context](artifacts/archify/structure/context-view.png) | Researcher and external providers | [JSON](artifacts/archify/structure/context-view.json) |
| [Containers](artifacts/archify/structure/logical-view.png) | Dashboard, API, worker, PostgreSQL | [JSON](artifacts/archify/structure/logical-view.json) |
| [API components](artifacts/archify/structure/component-view-1.png) | Routes, ingestion, WebSocket, adapters | [JSON](artifacts/archify/structure/component-view-1.json) |
| [Worker components](artifacts/archify/structure/component-view-2.png) | Jobs, search, backtests, ranking, news | [JSON](artifacts/archify/structure/component-view-2.json) |

### Processes and states

| Diagram | Explains | Source |
|---|---|---|
| [Live chart sequence](artifacts/archify/process/process-view-1.png) | Subscription, recovery, browser updates | [JSON](artifacts/archify/process/process-view-1.json) |
| [Search and backtest](artifacts/archify/process/process-view-2.png) | Candidate jobs, results, ranking | [JSON](artifacts/archify/process/process-view-2.json) |
| [News sequence](artifacts/archify/process/process-view-3.png) | Fetch, classification, snapshot | [JSON](artifacts/archify/process/process-view-3.json) |
| [Search run states](artifacts/archify/process/state-machines-1.png) | Run, pause, resume, completion | [JSON](artifacts/archify/process/state-machines-1.json) |
| [Market stream states](artifacts/archify/process/state-machines-2-market.png) | Disconnect, backfill, recovery | [JSON](artifacts/archify/process/state-machines-2-market.json) |
| [Durable job states](artifacts/archify/process/state-machines-2-job.png) | Claim, retry, terminal outcomes | [JSON](artifacts/archify/process/state-machines-2-job.json) |

### Data

| Diagram | Explains | Source |
|---|---|---|
| [Market flow](artifacts/archify/data/data-flow-market.png) | Normalized candles and charts | [JSON](artifacts/archify/data/data-flow-market.json) |
| [Experiment flow](artifacts/archify/data/data-flow-experiments.png) | Search, backtest, saved inputs | [JSON](artifacts/archify/data/data-flow-experiments.json) |
| [News flow](artifacts/archify/data/data-flow-news.png) | Items, classifications, snapshots | [JSON](artifacts/archify/data/data-flow-news.json) |
| [Domain model](artifacts/archify/data/domain-model.png) | Conceptual entities and associations | [JSON](artifacts/archify/data/domain-model.json) |
| [Logical storage](artifacts/archify/data/storage-view.png) | Proposed tables and keys | [JSON](artifacts/archify/data/storage-view.json) |

### Operations

| Diagram | Explains | Source |
|---|---|---|
| [Local deployment](artifacts/archify/operations/deployment-view.png) | Proposed Ubuntu/Docker topology | [JSON](artifacts/archify/operations/deployment-view.json) |
| [Trust boundaries](artifacts/archify/operations/security-view.png) | External input and demo limits | [JSON](artifacts/archify/operations/security-view.json) |
| [Bounded capacity](artifacts/archify/operations/scalability-view.png) | Ingestion, jobs, model, clients | [JSON](artifacts/archify/operations/scalability-view.json) |

### Capability overview

| Diagram | Explains | Source |
|---|---|---|
| [MVP capability tree](artifacts/archify/capabilities/proposal-feature-tree.png) | Included and excluded scope | [JSON](artifacts/archify/capabilities/proposal-feature-tree.json) |
| [Strategy composition](artifacts/archify/capabilities/proposal-strategy-composition.png) | Built-in and composite relationships | [JSON](artifacts/archify/capabilities/proposal-strategy-composition.json) |

## Sources of truth and open decisions

The [OpenSpec proposal](../openspec/changes/bootstrap-crypto-strategy-lab/proposal.md) defines scope; its [design](../openspec/changes/bootstrap-crypto-strategy-lab/design.md) records the selected architecture. The proposed capability specs cover [market data](../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [realtime dashboard](../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md), [strategy engine](../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md), [backtesting](../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md), [search](../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [leaderboard](../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md), and [news sentiment](../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md). No living spec is in `openspec/specs/` yet.

The [ADR index](architecture/adr/README.md) summarizes selected decisions. [Architecture decision gates](architecture/decision-gates.md) track unresolved capability decisions and when they must be settled. The end-of-data backtest rule has been accepted and is recorded in ADR-006. Diagrams do not settle requirements or open decisions.

## Operations

- [Local operations runbook](operations/local-runbook.md)
