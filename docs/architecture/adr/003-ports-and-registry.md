# ADR-003: ports and explicit strategy registry

How ports and explicit registration keep provider and strategy changes local; this is a design decision, not implemented behavior.

The worker view shows strategy analysis behind the backtest boundary; registration remains explicit.

![Proposed component view 2 diagram](../../artifacts/archify/structure/component-view-2.png)

[Editable Archify source](../../artifacts/archify/structure/component-view-2.json) | [Interactive view](../../artifacts/archify/structure/component-view-2.html)

**Status:** selected and implemented for Issue #9; evaluator and backtest integration remain in tasks 3.6?3.7.

**Decision:** Consumer-defined ports isolate market/news providers, search methods and sentiment analyzers. Pure strategies implement `analyze(context) -> BUY | SELL | HOLD` and register explicitly at startup; definitions are versioned.

**Why and when:** The course asks how a new MACD strategy or market provider changes a small area while existing backtests and dashboard behavior remain stable. Dynamic code execution and filesystem discovery hide dependencies and are outside scope.

**Consequences:** A new strategy requires code deployment and restart. The Issue #9 core provides immutable versioned definitions, a schema-aware registry, exact-version composite resolution, and contract/import-boundary tests. The evaluator must supply the documented precomputed indicator keys when task 3.6 is implemented. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [strategy spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md).
