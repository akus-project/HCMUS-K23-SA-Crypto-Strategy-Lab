"""Pure sentiment-threshold strategy and explicit registry helper."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite

from lab.strategy.domain import Signal, Strategy, StrategyContext
from lab.strategy.registry import StrategyRegistry


@dataclass(frozen=True, slots=True)
class SentimentStrategy:
    """Pure sentiment-threshold strategy reading context.sentiment."""

    positive_threshold: float = 0.2
    negative_threshold: float = -0.2

    def __post_init__(self) -> None:
        for name, value in (
            ("positive_threshold", self.positive_threshold),
            ("negative_threshold", self.negative_threshold),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or value < -1.0
                or value > 1.0
            ):
                raise ValueError(f"{name} must be a finite number in [-1, 1]")
        if self.negative_threshold >= self.positive_threshold:
            raise ValueError("negative_threshold must be less than positive_threshold")

    def analyze(self, context: StrategyContext) -> Signal:
        sentiment = context.sentiment
        if sentiment is None or isinstance(sentiment, bool) or not isfinite(sentiment):
            return Signal.HOLD
        if sentiment > self.positive_threshold:
            return Signal.BUY
        if sentiment < self.negative_threshold:
            return Signal.SELL
        return Signal.HOLD


def _sentiment_factory(parameters: Mapping[str, object]) -> Strategy:
    allowed = {"positive_threshold", "negative_threshold"}
    unknown = parameters.keys() - allowed
    if unknown:
        raise ValueError(f"unknown strategy parameters: {', '.join(sorted(unknown))}")
    pos = parameters.get("positive_threshold", 0.2)
    neg = parameters.get("negative_threshold", -0.2)
    if isinstance(pos, bool) or not isinstance(pos, (int, float)):
        raise ValueError("positive_threshold must be a finite number")
    if isinstance(neg, bool) or not isinstance(neg, (int, float)):
        raise ValueError("negative_threshold must be a finite number")
    return SentimentStrategy(float(pos), float(neg))


def register_sentiment_strategy(registry: StrategyRegistry) -> None:
    """Register the sentiment strategy on a StrategyRegistry without modifying lab.strategy."""
    registry.register(
        "sentiment",
        _sentiment_factory,
        {
            "type": "object",
            "properties": {
                "positive_threshold": {"type": "number", "minimum": -1.0, "maximum": 1.0},
                "negative_threshold": {"type": "number", "minimum": -1.0, "maximum": 1.0},
            },
        },
    )
