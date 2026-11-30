# Crypto Strategy Lab architecture

This page explains the selected boundaries, their rationale, and the decisions still open. Use the [documentation hub](../README.md) for the diagram catalog and reading order. The [active OpenSpec design](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md) selects Python/FastAPI; the [proposal](../../openspec/changes/bootstrap-crypto-strategy-lab/proposal.md) and seven delta specs define intended behavior. This is design documentation: no application code, migration, CI workflow, deployment, or measured performance exists.

## Runtime boundaries

The browser uses a React/TypeScript dashboard. One Python package has separate FastAPI and worker roles. The API owns REST, WebSocket fan-out, and one live Binance ingester; bounded workers own search, backtests, ranking, and news/sentiment. PostgreSQL holds state and durable jobs. These are C4 runtime containers, not seven services for seven capability specs. [ADR-001](adr/001-python-two-roles.md) chooses two roles to separate realtime I/O from CPU work; [ADR-002](adr/002-postgres-queue.md) chooses one durable store and queue instead of another stateful broker.

![Proposed dashboard, API, worker, and PostgreSQL containers](../artifacts/archify/structure/logical-view.png)

[Editable Archify source](../artifacts/archify/structure/logical-view.json) | [Interactive view](../artifacts/archify/structure/logical-view.html) | [Container detail](logical-view.md)

Provider adapters normalize external data before application services or the browser consume it. Strategy plugins are pure and registered explicitly. [ADR-003](adr/003-ports-and-registry.md) records this change boundary; the [component view](component-view.md) shows data ownership. PostgreSQL notifications signal that a client should refetch; the database remains authoritative.

## Requirements map

| Proposed capability | Primary architecture views | Product view |
|---|---|---|
| [Market data](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md) | [Components](component-view.md), [data flow](data-flow.md), [states](state-machines.md) | [Realtime](../design/user-flows.md#2-realtime-charts) |
| [Realtime dashboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md) | [Containers](logical-view.md), [process](process-view.md) | [Realtime](../design/user-flows.md#2-realtime-charts) |
| [Strategy engine](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md) | [Components](component-view.md), [domain](domain-model.md) | [Discovery](../design/user-flows.md#3-strategy-configuration-and-bounded-discovery) |
| [Backtesting](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md) | [Process](process-view.md), [storage](storage-view.md) | [Backtest](../design/user-flows.md#4-backtest-and-trade-inspection) |
| [Search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md) | [Process](process-view.md), [states](state-machines.md) | [Discovery](../design/user-flows.md#3-strategy-configuration-and-bounded-discovery) |
| [Leaderboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md) | [Data flow](data-flow.md), [storage](storage-view.md) | [Ranking](../design/user-flows.md#5-leaderboard-and-experiment-traceability) |
| [News and sentiment](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md) | [Process](process-view.md), [data flow](data-flow.md) | [News](../design/user-flows.md#6-news-and-sentiment) |

The [repository copy of the course brief](../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) prioritizes modifiability, realtime recovery, traceable experiments, and an explainable architecture. Its technology examples do not require microservices or a broker. The [quality attributes](quality-attributes.md) turn these drivers into review scenarios. [ADRs](adr/README.md) record selected patterns and trade-offs.

## Decisions that remain open

The active design describes the final backtest position both as marked to market and as closed; exit fees and trade count need one rule. Historical sentiment needs point-in-time inputs and a model identity for reproducible sentiment backtests. Null Sharpe and profit-factor ranking, queue scheduling under bounded worker capacity, RSS content availability, model licensing and packaging, and Azure deployment remain unresolved. The approved [UI mockup](../design/mockups/crypto-strategy-lab.html) does not show every required pause/resume, traceability, or error control. Preserve these gaps during implementation review rather than letting a simplified diagram decide them.
