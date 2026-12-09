from __future__ import annotations

import pytest
from test_backtest import SequenceStrategy, candles

from lab.backtest.engine import simulate
from lab.strategy.domain import Signal


def test_metrics_are_independent_of_strategy_and_no_trade_nulls() -> None:
    from lab.backtest.evaluation import evaluate

    history = candles()
    result = simulate(
        history,
        SequenceStrategy((Signal.BUY, Signal.BUY, Signal.SELL, Signal.HOLD, Signal.HOLD)),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
    )
    metrics = evaluate(result, timeframe="1m")
    assert metrics.trade_count == 2
    assert metrics.net_pnl == pytest.approx(-90.909090909)
    assert metrics.total_return == pytest.approx(-1 / 11)
    assert metrics.win_rate == pytest.approx(0.5)
    assert metrics.max_drawdown == pytest.approx(0.25)
    assert metrics.profit_factor == pytest.approx(0.5)
    assert metrics.sharpe_ratio is not None and metrics.sharpe_ratio < 0
    assert evaluate(result, timeframe="1m") == metrics

    no_trades = simulate(
        history,
        SequenceStrategy((Signal.HOLD,) * 5),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
    )
    empty = evaluate(no_trades, timeframe="1m")
    assert (
        empty.trade_count,
        empty.total_return,
        empty.net_pnl,
        empty.win_rate,
        empty.max_drawdown,
        empty.profit_factor,
        empty.sharpe_ratio,
    ) == (0, 0, 0, 0, 0, None, None)
