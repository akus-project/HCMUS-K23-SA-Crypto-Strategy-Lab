"""Unit tests for SentimentStrategy and its registry contract."""

from __future__ import annotations

import pytest

from lab.news import SentimentStrategy, register_sentiment_strategy
from lab.strategy import Signal, StrategyContext, create_default_registry


def _context(sentiment: float | None) -> StrategyContext:
    return StrategyContext(symbol="BTCUSDT", timeframe="1h", candles=(), sentiment=sentiment)


@pytest.mark.parametrize(
    ("sentiment", "expected"),
    [
        (0.21, Signal.BUY),
        (0.95, Signal.BUY),
        (-0.21, Signal.SELL),
        (-1.0, Signal.SELL),
        (0.2, Signal.HOLD),
        (-0.2, Signal.HOLD),
        (0.0, Signal.HOLD),
        (None, Signal.HOLD),
        (float("nan"), Signal.HOLD),
        (float("inf"), Signal.HOLD),
    ],
)
def test_sentiment_strategy_thresholds_and_missing_inputs(
    sentiment: float | None, expected: Signal
) -> None:
    strategy = SentimentStrategy(positive_threshold=0.2, negative_threshold=-0.2)
    assert strategy.analyze(_context(sentiment)) == expected


@pytest.mark.parametrize(
    ("positive", "negative"),
    [
        (0.2, 0.2),
        (0.1, 0.3),
        (1.1, -0.2),
        (0.2, -1.1),
        (float("nan"), -0.2),
    ],
)
def test_sentiment_strategy_rejects_invalid_thresholds(positive: float, negative: float) -> None:
    with pytest.raises(ValueError):
        SentimentStrategy(positive_threshold=positive, negative_threshold=negative)


def test_sentiment_strategy_is_registered_with_validated_schema() -> None:
    registry = create_default_registry()
    assert "sentiment" not in registry.registered_ids
    register_sentiment_strategy(registry)
    assert "sentiment" in registry.registered_ids

    default_strategy = registry.create("sentiment", {})
    assert default_strategy.analyze(_context(0.5)) == Signal.BUY
    assert default_strategy.analyze(_context(-0.5)) == Signal.SELL
    assert default_strategy.analyze(_context(0.0)) == Signal.HOLD

    custom = registry.create("sentiment", {"positive_threshold": 0.4, "negative_threshold": -0.4})
    assert custom.analyze(_context(0.3)) == Signal.HOLD
    assert custom.analyze(_context(0.5)) == Signal.BUY

    with pytest.raises(ValueError):
        registry.create("sentiment", {"unknown": 1})
    with pytest.raises(ValueError):
        registry.create("sentiment", {"positive_threshold": 1.5})
    with pytest.raises(ValueError):
        registry.create("sentiment", {"positive_threshold": -0.1, "negative_threshold": 0.1})
