from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from lab.market import Candle
from lab.strategy.domain import Signal, StrategyContext


def candles() -> list[Candle]:
    return [
        Candle(
            "BTCUSDT",
            "1m",
            datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=i),
            Decimal(str(price)),
            Decimal(str(price + 1)),
            Decimal(str(price - 1)),
            Decimal(str(price)),
            Decimal("2"),
            True,
        )
        for i, price in enumerate((100, 110, 120, 90, 80))
    ]


def execution_bars(opens_and_closes: tuple[tuple[int, int], ...]) -> list[Candle]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    result = []
    for index, (open_price, close_price) in enumerate(opens_and_closes):
        result.append(
            Candle(
                "BTCUSDT",
                "1m",
                start + timedelta(minutes=index),
                Decimal(open_price),
                Decimal(max(open_price, close_price) + 1),
                Decimal(min(open_price, close_price) - 1),
                Decimal(close_price),
                Decimal("2"),
                True,
            )
        )
    return result


class SequenceStrategy:
    def __init__(self, signals: tuple[Signal, ...]) -> None:
        self.signals = signals

    def analyze(self, context: StrategyContext) -> Signal:
        return self.signals[len(context.candles) - 1]


def test_next_open_no_pyramiding_reversal_and_final_close() -> None:
    from lab.backtest.engine import simulate

    result = simulate(
        candles(),
        SequenceStrategy((Signal.BUY, Signal.BUY, Signal.SELL, Signal.HOLD, Signal.HOLD)),
        initial_equity=1000.0,
        fees_bps=0,
        slippage_bps=0,
    )
    assert len(result.trades) == 2
    assert result.trades[0].side == "long"
    assert result.trades[0].entry_price == 110
    assert result.trades[0].exit_price == 90
    assert result.trades[1].side == "short"
    assert result.trades[1].entry_price == 90
    assert result.trades[1].exit_price == 80
    assert result.trades[1].exit_reason == "end_of_data"
    assert result.trades[1].exit_time == candles()[-1].open_time + timedelta(minutes=1)
    assert result.trades[0].exit_time == result.trades[1].entry_time


def test_fee_and_slippage_apply_on_both_sides() -> None:
    from lab.backtest.engine import simulate

    result = simulate(
        candles()[:2],
        SequenceStrategy((Signal.BUY, Signal.HOLD)),
        initial_equity=1000.0,
        fees_bps=100,
        slippage_bps=100,
    )
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.entry_price == pytest.approx(111.1)
    assert trade.exit_price == pytest.approx(108.9)
    assert trade.fees > 0
    assert trade.pnl < 0
    assert result.equity[-1] == pytest.approx(1000 + trade.pnl)

    short_result = simulate(
        candles()[:2],
        SequenceStrategy((Signal.SELL, Signal.HOLD)),
        initial_equity=1000.0,
        fees_bps=100,
        slippage_bps=100,
    )
    short_trade = short_result.trades[0]
    assert short_trade.side == "short"
    assert short_trade.entry_price == pytest.approx(108.9)
    assert short_trade.exit_price == pytest.approx(111.1)
    assert short_trade.fees == pytest.approx(10.0 + 111.1 / 108.9 * 10.0)
    assert short_trade.pnl == pytest.approx(-2.2 / 108.9 * 1000 - (10.0 + 111.1 / 108.9 * 10.0))
    assert short_result.equity[-1] == pytest.approx(1000 + short_trade.pnl)


def test_independent_reversal_golden_uses_next_open_no_pyramiding_and_force_close() -> None:
    from lab.backtest.engine import simulate
    from lab.backtest.evaluation import evaluate

    history = execution_bars(((100, 100), (100, 100), (105, 105), (110, 110), (99, 99)))
    result = simulate(
        history,
        SequenceStrategy((Signal.BUY, Signal.BUY, Signal.SELL, Signal.HOLD, Signal.HOLD)),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
    )

    assert len(result.trades) == 2
    long, short = result.trades
    assert (long.side, long.entry_time, long.entry_price, long.quantity) == (
        "long",
        history[1].open_time,
        100,
        10,
    )
    assert (long.exit_time, long.exit_price, long.pnl, long.exit_reason) == (
        history[3].open_time,
        110,
        100,
        "reversal",
    )
    assert (short.side, short.entry_time, short.entry_price, short.quantity) == (
        "short",
        history[3].open_time,
        110,
        10,
    )
    assert (
        short.exit_time,
        short.exit_price,
        short.pnl,
        short.exit_reason,
    ) == (history[4].open_time + timedelta(minutes=1), 99, 110, "end_of_data")
    assert result.equity[-1] == 1210
    metrics = evaluate(result, timeframe="1m")
    assert metrics.net_pnl == pytest.approx(210)
    assert metrics.total_return == pytest.approx(0.21)
    assert metrics.trade_count == 2
    assert metrics.win_rate == 1


def test_flat_price_fee_golden_charges_ten_basis_points_per_side() -> None:
    from lab.backtest.engine import simulate

    result = simulate(
        execution_bars(((100, 100), (100, 100))),
        SequenceStrategy((Signal.BUY, Signal.HOLD)),
        initial_equity=1000,
        fees_bps=10,
        slippage_bps=0,
    )

    assert len(result.trades) == 1
    assert result.trades[0].fees == 2
    assert result.trades[0].pnl == -2
    assert result.equity[-1] == 998


def test_slippage_is_adverse_for_long_and_short_entry_and_exit() -> None:
    from lab.backtest.engine import simulate

    history = execution_bars(((100, 100), (100, 100)))
    long = simulate(
        history,
        SequenceStrategy((Signal.BUY, Signal.HOLD)),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=100,
    ).trades[0]
    short = simulate(
        history,
        SequenceStrategy((Signal.SELL, Signal.HOLD)),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=100,
    ).trades[0]

    assert (long.entry_price, long.exit_price) == (101, 99)
    assert long.quantity == pytest.approx(1000 / 101)
    assert long.pnl == pytest.approx(-2000 / 101)
    assert (short.entry_price, short.exit_price) == (99, 101)
    assert short.quantity == pytest.approx(1000 / 99)
    assert short.pnl == pytest.approx(-2000 / 99)


def test_invalid_or_insufficient_history_does_not_evaluate() -> None:
    from lab.backtest.engine import simulate

    strategy = SequenceStrategy((Signal.BUY,))
    with pytest.raises(ValueError):
        simulate(candles()[:1], strategy, initial_equity=1000, fees_bps=0, slippage_bps=0)
    with pytest.raises(ValueError):
        simulate(candles()[::-1], strategy, initial_equity=1000, fees_bps=0, slippage_bps=0)


def test_indicators_are_cached_by_dataset_and_parameter_window() -> None:
    from lab.backtest.indicators import indicator_snapshots
    from lab.strategy.builtins import MovingAverageStrategy, RsiStrategy
    from lab.strategy.composite import CompositeStrategy, MajorityPolicy

    composite = CompositeStrategy((MovingAverageStrategy(1, 2), RsiStrategy(2)), MajorityPolicy())
    first = indicator_snapshots(candles(), composite)
    second = indicator_snapshots(list(candles()), composite)
    assert first is second
    assert first[2]["sma:1"] == 120
    assert first[2]["sma:2"] == 115
    assert first[2]["rsi:2"] == 100
    assert "rsi:2" not in first[1]
