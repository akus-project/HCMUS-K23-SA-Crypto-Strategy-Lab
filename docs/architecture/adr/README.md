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

The React/TypeScript dashboard and explicit backtest execution are implemented. On [reviewed `main` `ad8b3f1`](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/commit/ad8b3f1fe875333388886b8b30480c2e9f00c4e8), synchronous visible ranking still shares the result transaction, while #79 implements a separate **PostgreSQL-only shadow** and atomic result outbox. [ADR-009's Redis relay/cutover](009-durable-events-proposal.md) remains a proposal. New ADRs distinguish design approval from implemented runtime.

**Staged evolution and proposals:** [ADR-008 — substitution and parallel research](008-substitution-and-replay-proposal.md) has shipped portions through #77/#78, but its target trials are not all passed. [ADR-009 — durable result events](009-durable-events-proposal.md) has shipped #79 PG shadow only; Redis Streams result delivery, independently recoverable rank ownership and cutover still belong to #80. [ADR-010 — proposed OIDC/owner-scoped security](010-multi-user-security-proposal.md) selects a *design-only* boundary for a future multi-user product; read its [threat model](../security-v2-8.md). None of these records changes the approval status of ADR-001–007 or by itself authorizes public deployment.
