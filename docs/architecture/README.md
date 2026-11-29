# Crypto Strategy Lab architecture

**Status:** design documentation for the proposed bootstrap, 2026-11-29. There is no application code, migration, CI workflow, deployed environment, or measured performance in this checkout. The [active OpenSpec design](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md) selects Python/FastAPI, one package with API and worker roles, PostgreSQL, and a React dashboard. The [proposal](../../openspec/changes/bootstrap-crypto-strategy-lab/proposal.md) and seven delta specs define intended scope; `openspec/specs/` has no living specs yet.

## What changed

Commit `c299417` replaced the earlier Go backend design with Python/FastAPI and a bounded worker process pool. It also selected a pretrained FinBERT sentiment adapter and Python architecture checks. Commit `3f76d81` clarified the proposal and framework inventory. Earlier uncommitted C4 drafts in another worktree still describe Go and are superseded by these Python views. The single dashboard, modular boundaries, PostgreSQL queue, Binance live data, and four approved UI screens remain in the latest design.

## Reading order

1. [Quality attributes](quality-attributes.md), [context](context-view.md), [logical containers](logical-view.md), [components](component-view.md).
2. [Product use cases](../design/use-case-diagram.md) and [user flows](../design/user-flows.md), then [processes](process-view.md) and [data flow](data-flow.md).
3. [Domain](domain-model.md), [storage](storage-view.md), [state machines](state-machines.md).
4. [Deployment](deployment-view.md), [security](security-view.md), [scalability](scalability-view.md), [observability](observability-view.md), [development](development-view.md), and [ADRs](adr/README.md).

Views are logical proposals unless labeled as approved. A C4 container is an independently running application or data store, not a microservice. Seven OpenSpec capabilities map to modules in two Python runtime roles. No diagram is proof of implementation.

## Requirements map

| Capability | Primary views | User-facing evidence |
|---|---|---|
| [Market data](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md) | Context, component, data flow, state machines | Realtime charts |
| [Realtime dashboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md) | Logical, process, deployment | Four chart screen |
| [Strategy engine](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md) | Component, domain, development | Discovery |
| [Backtesting](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md) | Process, domain, storage | Backtest results |
| [Strategy search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md) | Process, state machines, scalability | Search progress |
| [Leaderboard](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md) | Component, storage, data flow | Context Top-K |
| [News and sentiment](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md) | Process, data flow, security | News screen |

The course brief at `../sources/Crypto Strategy Lab – Đồ án cuối kỳ.pdf` (sections 32, 37, 40, 45) asks for modifiability, realtime recovery, isolation, traceability, and an explainable architecture. Its optional technology examples do not mandate microservices or a broker.

## Decisions that remain open

The final backtest position is both described as marked to market and as closed in the active design; exit fees and trade count cannot be derived consistently until that is resolved. Historical sentiment needs point-in-time inputs and a model identity before sentiment backtests can be reproducible. Leaderboard treatment of null Sharpe/profit factor is unclear. The queue orchestrator's waiting and worker capacity need a starvation-free rule. RSS content completeness, model licensing and asset packaging need review. Azure is named in the stack but no Azure topology is approved. The UI mockup does not show every required pause/resume, traceability, and error control. The active design calls for a demo script and root README once implementation exists; neither exists yet. It also names `docs/adr/` while this requested documentation set places decision records under `docs/architecture/adr/`. These are recorded in the relevant views as unresolved, not silently chosen.
