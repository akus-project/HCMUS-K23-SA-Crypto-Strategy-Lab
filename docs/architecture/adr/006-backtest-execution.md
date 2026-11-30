# ADR-006: explicit backtest execution and simulated short

Why the backtest engine uses explicit execution rules; the end-of-data rule remains unresolved and nothing is implemented.

The sequence places signal evaluation before persisted trades, metrics, and ranking.

![Proposed process view 2 diagram](../../artifacts/archify/process/process-view-2.png)

[Editable Archify source](../../artifacts/archify/process/process-view-2.json) | [Interactive view](../../artifacts/archify/process/process-view-2.html)

**Status:** selected in active OpenSpec design, with an unresolved end-of-data rule; unimplemented.

**Decision:** Evaluate a strategy after candle N closes and execute at candle N+1 open, with configured per-side fees/slippage, at most one position, and reversal closing before opening the opposite side. The Python engine and evaluator remain explicit modules rather than an opaque backtesting DSL.

**Why and when:** The course asks for explainable trade and metric results and strategy-independent evaluation. Explicit rules support golden tests and reruns using saved inputs.

**Consequences:** Shorting on spot candles is a simulation without borrow, funding, liquidation or margin costs; short returns can be optimistic. The design describes the final position as both marked to market and closed at final close. Its exit fee, trade count and metric treatment need a human decision before implementation. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [backtest spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md).
