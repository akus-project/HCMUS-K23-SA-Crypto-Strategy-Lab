# ADR-003: ports and explicit strategy registry

How ports and explicit registration keep provider and strategy changes local; this is a design decision, not implemented behavior.

The worker view shows strategy analysis behind the backtest boundary; registration remains explicit.

![Proposed component view 2 diagram](../../artifacts/archify/structure/component-view-2.png)

[Editable Archify source](../../artifacts/archify/structure/component-view-2.json) | [Interactive view](../../artifacts/archify/structure/component-view-2.html)

**Status:** selected in active OpenSpec design; unimplemented.

**Decision:** Consumer-defined ports isolate market/news providers, search methods and sentiment analyzers. Pure strategies implement `analyze(context) -> BUY | SELL | HOLD` and register explicitly at startup; definitions are versioned.

**Why and when:** The course asks how a new MACD strategy or market provider changes a small area while existing backtests and dashboard behavior remain stable. Dynamic code execution and filesystem discovery hide dependencies and are outside scope.

**Consequences:** A new strategy requires code deployment and restart. Contract and import-boundary tests must prove isolation. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [strategy spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md).
