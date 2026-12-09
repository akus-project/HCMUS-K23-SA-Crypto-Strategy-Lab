# ADR-006: explicit backtest execution and simulated short

Why the backtest engine uses explicit execution rules.

The sequence places signal evaluation before persisted trades, metrics, and ranking.

![Proposed process view 2 diagram](../../artifacts/archify/process/process-view-2.png)

[Editable Archify source](../../artifacts/archify/process/process-view-2.json) | [Interactive view](../../artifacts/archify/process/process-view-2.html)

**Status:** accepted in the active OpenSpec design; deterministic execution,
strategy-independent evaluation, and a transactional experiment ledger implemented.

**Decision:** Evaluate a strategy after candle N closes and execute at candle N+1 open, with configured per-side fees/slippage, at most one position, and reversal closing before opening the opposite side. The Python engine and evaluator remain explicit modules rather than an opaque backtesting DSL.

**Why and when:** The course asks for explainable trade and metric results and strategy-independent evaluation. Explicit rules support golden tests and reruns using saved inputs.

**Consequences:** Shorting on spot candles is a simulation without borrow, funding, liquidation or margin costs; short returns can be optimistic. An open position is force-closed at the last candle close, with exit slippage and fees applied, and included as a closed trade in metrics. The owner accepted this rule on 2026-11-30. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [backtest spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md).
