# ADR-003: ports and explicit strategy registry

**Status:** selected in active OpenSpec design; unimplemented.

**Decision:** Consumer-defined ports isolate market/news providers, search methods and sentiment analyzers. Pure strategies implement `analyze(context) -> BUY | SELL | HOLD` and register explicitly at startup; definitions are versioned.

**Why and when:** The course asks how a new MACD strategy or market provider changes a small area while existing backtests and dashboard behavior remain stable. Dynamic code execution and filesystem discovery hide dependencies and are outside scope.

**Consequences:** A new strategy requires code deployment and restart. Contract and import-boundary tests must prove isolation. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [strategy spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md).
