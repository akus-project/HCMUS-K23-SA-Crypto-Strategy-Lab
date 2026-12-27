# ADR-003: ports and explicit strategy registry

How implemented ports and explicit registration keep provider and strategy changes local.

The worker view shows strategy analysis behind the backtest boundary; registration remains explicit.

![Proposed component view 2 diagram](../../artifacts/archify/structure/component-view-2.png)

[Editable Archify source](../../artifacts/archify/structure/component-view-2.json) | [Interactive view](../../artifacts/archify/structure/component-view-2.html)

**Status:** selected and implemented for versioned strategy definitions, evaluation, backtests and recorded-source substitution. API-selected durable generator substitution and V2 parallel search are [proposed](008-substitution-and-replay-proposal.md), not implemented.

**Decision:** Consumer-defined ports isolate market/news providers, search methods and sentiment analyzers. Pure strategies implement `analyze(context) -> BUY | SELL | HOLD` and register explicitly at startup; definitions are versioned.

**Why and when:** The course asks how a new MACD strategy or market provider changes a small area while existing backtests and dashboard behavior remain stable. Dynamic code execution and filesystem discovery hide dependencies and are outside scope.

**Consequences:** A new strategy requires code deployment and restart. The core provides immutable versioned definitions, a schema-aware registry, exact-version composite resolution, and contract/import-boundary tests. [#64's substitution trials](../../operations/substitution-acceptance.md) cover the existing service/queue and recorded provider path, not a selectable API generator or live second exchange. Source: [design](../../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md), [strategy spec](../../../openspec/specs/strategy-engine/spec.md).
