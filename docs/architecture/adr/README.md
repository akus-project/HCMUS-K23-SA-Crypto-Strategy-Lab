# Architectural decisions

These short records summarize decisions from the [archived OpenSpec design](../../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md). They are not independent test evidence; see the [eight-question map](../defense-evidence.md) for measured and simulated results. For rejected alternatives, API surface, dependency inventory and trade-offs, read that design. Open questions are collected in the [architecture overview](../README.md#decisions-that-remain-open).

The container view locates the principal decisions in one proposed runtime. Each record below explains why its boundary was selected.

![Proposed logical view diagram](../../artifacts/archify/structure/logical-view.png)

[Editable Archify source](../../artifacts/archify/structure/logical-view.json) | [Interactive view](../../artifacts/archify/structure/logical-view.html)

| Decision | Why now / when applicable | Rejected approach | Consequence |
|---|---|---|---|
| [ADR-001: Python package and two roles](001-python-two-roles.md) | Rich chart backend and sentiment inference, with realtime separated from CPU work | Go plus Python sidecar; one in-memory process | Shared release; bounded background work required |
| [ADR-002: PostgreSQL queue](002-postgres-queue.md) | Durable search/backtest orchestration with one stateful dependency | Redis/RabbitMQ/Kafka or in-memory queue | Database contention and recovery semantics need tests |
| [ADR-003: ports and startup registry](003-ports-and-registry.md) | Add strategies/providers without changing evaluation | Dynamic loading or provider formats in core | Deployment/restart for new strategy; contract tests |
| [ADR-004: market stream and aggregation](004-market-stream.md) | One normalized source for live and historical candles | Independent streams per timeframe | Aggregation writes and reconnect/backfill work |
| [ADR-005: pretrained sentiment](005-sentiment.md) | News MVP without training pipeline | Custom training or hosted inference | Model assets, license and throughput need review |
| [ADR-006: backtest execution](006-backtest-execution.md) | Comparable, replayable historical results | Opaque backtesting library | Explicit execution rules; simulated short is optimistic |
| [ADR-007: WebSocket backpressure](007-websocket-backpressure.md) | Four live charts without unbounded client buffers | Polling or unbounded fan-out | Conflation can skip intermediate open-candle updates |

The React/TypeScript dashboard and explicit backtest execution are implemented. Leaderboard refresh currently shares the result transaction; an independently projected read model is [ADR-009's proposed change](009-durable-events-proposal.md), not the current runtime. New ADRs should distinguish approval from proposal.

**For review only (not yet accepted or implemented):** [ADR-008 — substitution and parallel research](008-substitution-and-replay-proposal.md) proposes strategy/indicator and durable-generator seams with ordered parallel acceptance; [ADR-009 — transactional result events](009-durable-events-proposal.md) selects an outbox, Redis Streams result delivery and separately recoverable rank projector, while PostgreSQL remains authoritative. Compare the PG-only fallback and staged evidence in the [target proposal](../refinement-proposal.md) and [verification matrix](../refinement-verification.md). Indexing an ADR here does not change the approval status of ADR-001–007.
