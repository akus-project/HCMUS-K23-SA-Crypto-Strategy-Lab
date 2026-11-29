# ADR-006: explicit backtest execution and simulated short

**Status:** selected in active OpenSpec design, with an unresolved end-of-data rule; unimplemented.

**Decision:** Evaluate a strategy after candle N closes and execute at candle N+1 open, with configured per-side fees/slippage, at most one position, and reversal closing before opening the opposite side. The Python engine and evaluator remain explicit modules rather than an opaque backtesting DSL.

**Why and when:** The course asks for explainable trade and metric results and strategy-independent evaluation. Explicit rules support golden tests and reruns using saved inputs.

**Consequences:** Shorting on spot candles is a simulation without borrow, funding, liquidation or margin costs; short returns can be optimistic. The design describes the final position as both marked to market and closed at final close. Its exit fee, trade count and metric treatment need a human decision before implementation. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [backtest spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md).
