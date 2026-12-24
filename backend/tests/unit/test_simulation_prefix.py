from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from lab.backtest import engine
from lab.backtest.evaluation import evaluate
from lab.backtest.experiments import ENGINE_VERSION, dataset_hash
from lab.market.models import Candle
from lab.strategy.builtins import (
    BollingerBandsStrategy,
    MovingAverageStrategy,
    RsiStrategy,
    SupportResistanceStrategy,
)
from lab.strategy.composite import CompositeStrategy, MajorityPolicy, WeightedPolicy
from lab.strategy.domain import Signal, StrategyContext


class PulseStrategy:
    def analyze(self, context: StrategyContext) -> Signal:
        phase = (len(context.candles) - 1) % 12
        return Signal.BUY if phase < 4 else Signal.SELL if phase < 8 else Signal.HOLD


def history() -> list[Candle]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    prices = [Decimal(100 + (index * 7 % 31)) for index in range(96)]
    return [
        Candle(
            "BTCUSDT",
            "5m",
            start + timedelta(minutes=5 * index),
            price,
            price + 2,
            price - 2,
            price + 1,
            Decimal("2"),
            True,
        )
        for index, price in enumerate(prices)
    ]


def strategy_for(kind):
    if kind == "pulse":
        return PulseStrategy()
    if kind == "ma":
        return MovingAverageStrategy(3, 8)
    if kind == "rsi":
        return RsiStrategy(4)
    if kind == "bollinger":
        return BollingerBandsStrategy(5, 1)
    if kind == "support":
        return SupportResistanceStrategy(5)
    children = (MovingAverageStrategy(3, 8), RsiStrategy(4))
    policy = MajorityPolicy() if kind == "majority" else WeightedPolicy((0.7, 0.3))
    return CompositeStrategy(children, policy)


@pytest.mark.parametrize(
    "kind", ["pulse", "ma", "rsi", "bollinger", "support", "majority", "weighted"]
)
@pytest.mark.parametrize(("fees", "slippage"), [(0, 0), (2, 1), (100, 100)])
def test_normal_simulation_matches_tuple_reference(monkeypatch, kind, fees, slippage):
    candles = history()
    identity = dataset_hash(candles)

    def run(tuple_reference):
        strategy = strategy_for(kind)
        analyze = type(strategy).analyze
        contexts = []
        signals = []

        def record(self, context):
            signal = analyze(self, context)
            if self is strategy:
                contexts.append(context)
                signals.append(signal)
            return signal

        with monkeypatch.context() as patch:
            patch.setattr(type(strategy), "analyze", record)
            if tuple_reference:
                # Reproduce the pre-optimization constructor and its normalization.
                patch.setattr(
                    engine, "_CandleHistoryView", lambda source, length: tuple(source[:length])
                )
            result = engine.simulate(
                candles,
                strategy,
                initial_equity=1000,
                fees_bps=fees,
                slippage_bps=slippage,
            )
        return result, contexts, signals

    expected, reference_contexts, reference_signals = run(True)
    actual, contexts, signals = run(False)
    assert actual == expected  # Includes ordered trades, fees, timestamps and complete equity.
    assert evaluate(actual, timeframe="5m") == evaluate(expected, timeframe="5m")
    assert signals == reference_signals
    for current, reference in zip(contexts, reference_contexts, strict=True):
        assert tuple(current.candles) == tuple(reference.candles)
        assert current.indicators == reference.indicators
        assert current.position == reference.position
    assert dataset_hash(candles) == identity
    assert ENGINE_VERSION == "1"
    if kind == "pulse":
        assert {trade.side for trade in actual.trades} == {"long", "short"}
        assert actual.trades[-1].exit_reason == "end_of_data"
        assert actual.trades[-1].exit_time == candles[-1].open_time + timedelta(minutes=5)
        assert actual.trades[0].exit_time == actual.trades[1].entry_time

    # Retained contexts must share validated candle values, not rebuild every prefix.
    assert contexts[0].candles[0] is contexts[-1].candles[0]
    for index, context in enumerate(contexts, 1):
        prefix = context.candles
        assert len(prefix) == index
        assert tuple(prefix) == tuple(reference_contexts[index - 1].candles)
        assert prefix[-1] == prefix[index - 1]
        assert prefix[:] == tuple(prefix)
        assert prefix[::-1] == tuple(reversed(tuple(prefix)))
        assert prefix[: len(candles) + 10] == tuple(prefix)
        with pytest.raises(IndexError):
            _ = prefix[index]
        with pytest.raises(IndexError):
            _ = prefix[-index - 1]
        with pytest.raises(TypeError):
            prefix[0] = prefix[0]
        with pytest.raises(FrozenInstanceError):
            prefix[0].close = 999


def test_future_bar_changes_do_not_change_prior_decisions(monkeypatch):
    candles = history()
    changed = list(candles)
    from dataclasses import replace

    changed[-1] = replace(changed[-1], close=Decimal("1000"), high=Decimal("1002"))
    observations = []
    analyze = MovingAverageStrategy.analyze

    def record(self, context):
        signal = analyze(self, context)
        observations.append((signal, tuple(context.candles)))
        return signal

    monkeypatch.setattr(MovingAverageStrategy, "analyze", record)
    for supplied in (candles, changed):
        engine.simulate(
            supplied, MovingAverageStrategy(3, 8), initial_equity=1000, fees_bps=2, slippage_bps=1
        )
    count = len(candles) - 1
    assert observations[:count] == observations[count:]
