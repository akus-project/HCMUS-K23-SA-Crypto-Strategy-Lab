# Crypto Strategy Lab architecture

This page explains implemented boundaries, their rationale, and decisions still open. Use the [documentation hub](../README.md) for the diagram catalog and reading order. The [archived OpenSpec design](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md) and living capability specs define intended behavior. On [reviewed `main` `ad8b3f1`](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/commit/ad8b3f1fe875333388886b8b30480c2e9f00c4e8), API, worker, PostgreSQL queue, atomic result outbox, PG-only shadow ranking and seven Analyze Code jobs exist; visible ranking remains synchronous. [Recorded-source local measurements](../operations/pre-v2-benchmark.md) are not general capacity or live exchange-close latency; [#48](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/48) still lacks its live Azure deployment gate. The [eight-question evidence map](defense-evidence.md) distinguishes observed trials from simulations and proposals. The [evolutionary architecture roadmap](evolution-roadmap.md) does not alter approved MVP decisions.

**Planning-only refinement (2026-12-26):** [Proposed target versus present implementation](refinement-proposal.md) and [scenario proofs/migration order](refinement-verification.md) select a bounded research-compute demonstration across all seven drivers and eight lecturer questions. [ADR-008](adr/008-substitution-and-replay-proposal.md) proposes executable substitution and parallel search; [ADR-009](adr/009-durable-events-proposal.md) proposes PostgreSQL outbox → Redis Streams → independently recoverable leaderboard projection, with a PostgreSQL-only comparator/rollback. The [V2 change/issue index](refinement-verification.md#implementation-order-and-linked-planning-issues) is a backlog, **not approval or implementation** of ADR-008/009 or replacement of ADR-001–007; phase-3 code, schema, dependency and UI changes require separate approval.

**V2.8 design-only security proposal:** [threat model and migration/negative gates](security-v2-8.md) and [ADR-010](adr/010-multi-user-security-proposal.md) extend the trusted demo toward private, authenticated multi-user research without implementing identity, ownership, limits or public ingress. V2.1–V2.3 have independent shipped evidence; #80–#83, #63 and #48 retain their own uncompleted gates. V2.8 now has linked planning changes below; implementation and exposure still require separate approval. Existing teammate checklists are unchanged.

**V2.8 implementation planning (not implementation approval):** [dependency map and six linked issues #99–#104](v2-8-security-plan.md) divide identity, private ownership/migration, admission, private rank/WS, service isolation and independent verification. The merged design PR #98 authorized planning, not runtime changes; all future tasks remain unchecked.

## Runtime boundaries

The browser uses a React/TypeScript dashboard. One Python package has separate FastAPI and worker roles. The API owns REST, WebSocket fan-out, and one live Binance ingester; bounded workers own search, backtests, synchronous ranking, and news collection. The worker has a configurable Gemini analyzer path and a local FinBERT adapter, but accepted real local-model packaging/readback remains with [#63](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/63). PostgreSQL holds state and durable jobs. These are C4 runtime containers, not seven services for seven capability specs. [ADR-001](adr/001-python-two-roles.md) chooses two roles to separate realtime I/O from CPU work; [ADR-002](adr/002-postgres-queue.md) chooses one durable store and queue instead of another stateful broker.

![Proposed dashboard, API, worker, and PostgreSQL containers](../artifacts/archify/structure/logical-view.png)

[Editable Archify source](../artifacts/archify/structure/logical-view.json) | [Interactive view](../artifacts/archify/structure/logical-view.html) | [Container detail](logical-view.md)

Provider adapters normalize external data before application services or the browser consume it. Strategy plugins are pure and registered explicitly. [ADR-003](adr/003-ports-and-registry.md) records this change boundary; the [component view](component-view.md) shows data ownership. PostgreSQL notifications signal that a client should refetch; the database remains authoritative.

## Requirements map

| Proposed capability | Primary architecture views | Product view |
|---|---|---|
| [Market data](../../openspec/specs/market-data/spec.md) | [Components](component-view.md), [data flow](data-flow.md), [states](state-machines.md) | [Realtime](../design/user-flows.md#2-realtime-charts) |
| [Realtime dashboard](../../openspec/specs/realtime-dashboard/spec.md) | [Containers](logical-view.md), [process](process-view.md) | [Realtime](../design/user-flows.md#2-realtime-charts) |
| [Strategy engine](../../openspec/specs/strategy-engine/spec.md) | [Components](component-view.md), [domain](domain-model.md) | [Discovery](../design/user-flows.md#3-strategy-configuration-and-bounded-discovery) |
| [Backtesting](../../openspec/specs/backtesting/spec.md) | [Process](process-view.md), [storage](storage-view.md) | [Backtest](../design/user-flows.md#4-backtest-and-trade-inspection) |
| [Search](../../openspec/specs/strategy-search/spec.md) | [Process](process-view.md), [states](state-machines.md) | [Discovery](../design/user-flows.md#3-strategy-configuration-and-bounded-discovery) |
| [Leaderboard](../../openspec/specs/leaderboard/spec.md) | [Data flow](data-flow.md), [storage](storage-view.md) | [Ranking](../design/user-flows.md#5-leaderboard-and-experiment-traceability) |
| [News and sentiment](../../openspec/specs/news-sentiment/spec.md) | [Process](process-view.md), [data flow](data-flow.md) | [News](../design/user-flows.md#6-news-and-sentiment) |
| [Operations](../../openspec/specs/operations/spec.md) | [Deployment](deployment-view.md), [observability](observability-view.md), [local runbook](../operations/local-runbook.md) | Cross-cutting task 3.15 |

The [repository copy of the course brief](../proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) prioritizes modifiability, realtime recovery, traceable experiments, and an explainable architecture. Its technology examples do not require microservices or a broker. The [quality attributes](quality-attributes.md) turn these drivers into review scenarios. [ADRs](adr/README.md) record selected patterns and trade-offs.

## Course-to-implementation traceability

The living OpenSpec capability specs define observable behavior. Task IDs below point
to the archived implementation checklist; task-level acceptance criteria name the evidence
required before completion. PR3 implements the seven named Actions jobs; the scaffold and
CI tasks are checked after the passing run.

| Course MVP requirement | Capability specification | Architecture and decision record | Tasks | Acceptance and verification |
|---|---|---|---|---|
| Binance market data, historical candles, realtime updates, recovery | [Market data](../../openspec/specs/market-data/spec.md) | [Components](component-view.md), [data flow](data-flow.md), [ADR-004](adr/004-market-stream.md) | 3.1-3.2 | Closed-range, aggregation, reconnect, gap recovery, and idempotency scenarios; `CI / integration` |
| Realtime dashboard with up to four charts, indicators, volume, and trade markers | [Realtime dashboard](../../openspec/specs/realtime-dashboard/spec.md) | [Containers](logical-view.md), [process](process-view.md), [UI v0.2 revision in review](../design/approvals.md) | 3.3, 3.11 | Four independent chart states, overlays, volume, trade selection, and connection/error states; `CI / web` |
| Four strategies, composable policies, versioned definitions | [Strategy engine](../../openspec/specs/strategy-engine/spec.md) | [Domain model](domain-model.md), [ADR-003](adr/003-ports-and-registry.md) | 3.4-3.5 | Contract, built-in signal, combination, and immutable-version scenarios; `CI / unit`, `CI / integration` |
| Historical backtest, long/short, fees/slippage, metrics, reproducible experiments | [Backtesting](../../openspec/specs/backtesting/spec.md) | [Process](process-view.md), [storage](storage-view.md), [ADR-006](adr/006-backtest-execution.md) | 3.6-3.7 | Golden trade/metric fixtures including final-candle closure and repeatable dataset hashes; `CI / unit`, `CI / integration` |
| Bounded random strategy search with progress and pause/resume | [Search](../../openspec/specs/strategy-search/spec.md) | [Process](process-view.md), [states](state-machines.md), [ADR-002](adr/002-postgres-queue.md) | 3.8-3.9 | Seeded generation, stop conditions, failure isolation, fairness, and pause/resume recovery; `CI / integration` |
| Context-scoped Top-K results, sortable metrics, experiment inspection | [Leaderboard](../../openspec/specs/leaderboard/spec.md) | [Data flow](data-flow.md), [storage](storage-view.md) | 3.10-3.11 | Rank, tie-break, null policy, sorting, updates, and traceability scenarios; `CI / unit`, `CI / integration`, `CI / web` |
| Collect/store news, classify sentiment, show distribution, use sentiment strategy | [News and sentiment](../../openspec/specs/news-sentiment/spec.md) | [Process](process-view.md), [data flow](data-flow.md), [ADR-005](adr/005-sentiment.md) | 3.12-3.14 | Normalization, point-in-time inputs, model identity, distribution, strategy, and failure isolation; `CI / integration` |
| Local operational health, correlated logs, queue metrics, and run/rollback evidence | [Operations](../../openspec/specs/operations/spec.md) | [Deployment](deployment-view.md), [observability](observability-view.md), [local runbook](../operations/local-runbook.md) | 3.15 | Compose health/readiness and rollback verification; `CI / integration`, `CI / docs` |

Cross-cutting repository setup and verification precede capability work: tasks 1.1–1.3
establish the scaffold and harness, while tasks 2.1–2.3 add the named CI gates. See
[`tasks.md`](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/tasks.md) for dependencies,
measurable acceptance criteria, and all required verification jobs.

## Decisions that remain open

The final-candle backtest rule is settled: force-close with exit costs and count it as a
closed trade ([ADR-006](adr/006-backtest-execution.md)). Capability-specific unresolved
decisions and their resolution gates are tracked in the
[decision register](decision-gates.md); none blocks the repository scaffold and harness.
The approved [UI mockup](../design/mockups/crypto-strategy-lab-v0.2.html) remains the visual
source of truth. Any material layout, component, or feature change requires a new approval
under the existing [UI workflow](../design/figma-workflow.md).
