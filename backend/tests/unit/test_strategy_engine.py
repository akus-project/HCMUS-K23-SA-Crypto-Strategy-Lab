from __future__ import annotations

from dataclasses import dataclass

import pytest

from lab.strategy import (
    BollingerBandsStrategy,
    CompositeStrategy,
    MajorityPolicy,
    MovingAverageStrategy,
    RsiStrategy,
    Signal,
    Strategy,
    StrategyContext,
    StrategyDefinition,
    SupportResistanceStrategy,
    WeightedPolicy,
    create_default_registry,
)


@dataclass(frozen=True)
class Candle:
    high: float
    low: float
    close: float


class FixedStrategy:
    def __init__(self, signal: Signal) -> None:
        self.signal = signal

    def analyze(self, context: StrategyContext) -> Signal:
        return self.signal


def context(
    closes: list[float], highs: list[float] | None = None, lows: list[float] | None = None
) -> StrategyContext:
    highs = highs or closes
    lows = lows or closes
    return StrategyContext(
        symbol="BTCUSDT",
        timeframe="1m",
        candles=tuple(
            Candle(high=high, low=low, close=close)
            for high, low, close in zip(highs, lows, closes, strict=True)
        ),
    )


def test_strategy_registry_accepts_a_test_only_strategy_without_engine_changes() -> None:
    registry = create_default_registry()
    registry.register("test.always_buy", lambda parameters: FixedStrategy(Signal.BUY))

    strategy: Strategy = registry.create("test.always_buy")

    assert strategy.analyze(context([1.0])) is Signal.BUY
    assert (
        registry.create("moving_average", {"fast_window": 2, "slow_window": 3}).analyze(
            context([1.0, 2.0, 3.0])
        )
        is Signal.BUY
    )


@pytest.mark.parametrize(
    ("strategy", "prices", "expected"),
    [
        (MovingAverageStrategy(fast_window=2, slow_window=3), [1, 2, 3], Signal.BUY),
        (MovingAverageStrategy(fast_window=2, slow_window=3), [3, 2, 1], Signal.SELL),
        (MovingAverageStrategy(fast_window=2, slow_window=3), [1, 1, 1], Signal.HOLD),
        (RsiStrategy(period=3, oversold=30, overbought=70), [1, 2, 3, 4], Signal.SELL),
        (RsiStrategy(period=3, oversold=30, overbought=70), [4, 3, 2, 1], Signal.BUY),
        (BollingerBandsStrategy(period=3, standard_deviations=1.0), [10, 10, 20], Signal.SELL),
        (BollingerBandsStrategy(period=3, standard_deviations=1.0), [10, 10, 0], Signal.BUY),
        (SupportResistanceStrategy(lookback=3), [8, 8, 8, 11], Signal.BUY),
        (SupportResistanceStrategy(lookback=3), [8, 8, 8, 5], Signal.SELL),
    ],
)
def test_builtin_strategies_return_configured_signals(
    strategy: Strategy, prices: list[float], expected: Signal
) -> None:
    assert strategy.analyze(context(prices)) is expected


@pytest.mark.parametrize(
    "strategy",
    [
        MovingAverageStrategy(fast_window=2, slow_window=3),
        RsiStrategy(period=3),
        BollingerBandsStrategy(period=3),
        SupportResistanceStrategy(lookback=3),
    ],
)
def test_builtins_return_hold_when_required_history_is_missing(strategy: Strategy) -> None:
    assert strategy.analyze(context([1.0, 2.0])) is Signal.HOLD


def test_strategy_context_requires_symbol_and_timeframe() -> None:
    with pytest.raises(ValueError):
        StrategyContext(symbol="", timeframe="1m", candles=())


def test_empty_or_incomplete_market_input_returns_hold() -> None:
    empty = StrategyContext(symbol="BTCUSDT", timeframe="1m", candles=())
    assert MovingAverageStrategy(fast_window=1, slow_window=2).analyze(empty) is Signal.HOLD

    @dataclass(frozen=True)
    class IncompleteCandle:
        close: float

    incomplete = StrategyContext(
        symbol="BTCUSDT", timeframe="1m", candles=(IncompleteCandle(1), IncompleteCandle(2))
    )
    assert SupportResistanceStrategy(lookback=1).analyze(incomplete) is Signal.HOLD


def test_registry_rejects_duplicate_registration() -> None:
    registry = create_default_registry()

    with pytest.raises(ValueError, match="already registered"):
        registry.register("moving_average", lambda parameters: FixedStrategy(Signal.BUY))


def test_composites_handle_majority_ties_and_weight_thresholds() -> None:
    strategies = {
        "buy": FixedStrategy(Signal.BUY),
        "sell": FixedStrategy(Signal.SELL),
        "hold": FixedStrategy(Signal.HOLD),
    }
    majority = CompositeStrategy(
        (strategies["buy"], strategies["buy"], strategies["hold"]), MajorityPolicy()
    )
    tie = CompositeStrategy((strategies["buy"], strategies["sell"]), MajorityPolicy())
    weighted = CompositeStrategy(
        (strategies["buy"], strategies["sell"], strategies["hold"]),
        WeightedPolicy((0.8, 0.2, 1.0), positive_threshold=0.3, negative_threshold=-0.3),
    )

    assert majority.analyze(context([1])) is Signal.BUY
    assert tie.analyze(context([1])) is Signal.HOLD
    assert weighted.analyze(context([1])) is Signal.BUY


def test_weighted_threshold_boundaries_return_hold() -> None:
    composite = CompositeStrategy(
        (FixedStrategy(Signal.BUY), FixedStrategy(Signal.HOLD)),
        WeightedPolicy((0.5, 0.0), positive_threshold=0.5, negative_threshold=-0.5),
    )

    assert composite.analyze(context([1])) is Signal.HOLD


def test_strategy_definition_revision_preserves_prior_version_and_parameters() -> None:
    first = StrategyDefinition.create("moving_average", "Moving Average", {"fast": 5}, "trend")
    second = first.revise({"fast": 8})

    assert first.version == 1
    assert second.version == 2
    assert first.parameters["fast"] == 5
    assert second.parameters["fast"] == 8
    with pytest.raises(TypeError):
        first.parameters["fast"] = 10  # type: ignore[index]


def test_weighted_policy_returns_sell_below_negative_threshold() -> None:
    composite = CompositeStrategy(
        (FixedStrategy(Signal.SELL), FixedStrategy(Signal.HOLD)),
        WeightedPolicy((0.6, 0.0), positive_threshold=0.3, negative_threshold=-0.3),
    )

    assert composite.analyze(context([1])) is Signal.SELL


def test_registry_rejects_unknown_and_mistyped_parameters() -> None:
    registry = create_default_registry()

    with pytest.raises(ValueError, match="unknown strategy parameters"):
        registry.create("moving_average", {"not_a_window": 3})
    with pytest.raises(ValueError, match="fast_window must be an integer"):
        registry.create("moving_average", {"fast_window": 1.5})


def test_strategy_definition_deeply_freezes_json_parameters() -> None:
    parameters = {"bands": [{"period": 5}]}
    definition = StrategyDefinition.create("rsi", "RSI", parameters)
    parameters["bands"][0]["period"] = 9

    assert definition.parameters["bands"][0]["period"] == 5
    with pytest.raises(TypeError):
        definition.parameters["bands"][0]["period"] = 7
