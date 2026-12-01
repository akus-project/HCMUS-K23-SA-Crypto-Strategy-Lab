"""Composition policies that preserve the strategy contract."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite
from typing import Protocol

from lab.strategy.domain import Signal, Strategy, StrategyContext


class CombinationPolicy(Protocol):
    def combine(self, signals: tuple[Signal, ...]) -> Signal: ...


@dataclass(frozen=True, slots=True)
class MajorityPolicy:
    def combine(self, signals: tuple[Signal, ...]) -> Signal:
        if len(signals) < 2:
            raise ValueError("a composite requires at least two strategies")
        counts = {signal: signals.count(signal) for signal in Signal}
        winner = max(Signal, key=counts.__getitem__)
        return winner if counts[winner] > len(signals) / 2 else Signal.HOLD


@dataclass(frozen=True, slots=True)
class WeightedPolicy:
    weights: tuple[float, ...]
    positive_threshold: float = 0.3
    negative_threshold: float = -0.3

    def __post_init__(self) -> None:
        object.__setattr__(self, "weights", tuple(self.weights))
        if any(
            isinstance(weight, bool) or not isinstance(weight, (int, float)) or not isfinite(weight)
            for weight in self.weights
        ):
            raise ValueError("weights must be finite numbers")
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value)
            for value in (self.positive_threshold, self.negative_threshold)
        ):
            raise ValueError("thresholds must be finite numbers")
        if self.negative_threshold >= 0 or self.positive_threshold <= 0:
            raise ValueError("thresholds must be negative and positive respectively")
        if self.negative_threshold >= self.positive_threshold:
            raise ValueError("negative threshold must be below positive threshold")

    def combine(self, signals: tuple[Signal, ...]) -> Signal:
        if len(signals) < 2 or len(signals) != len(self.weights):
            raise ValueError(
                "weighted composites require at least two matching strategies and weights"
            )
        values = {Signal.BUY: 1, Signal.HOLD: 0, Signal.SELL: -1}
        score = sum(
            Fraction(str(weight)) * values[signal]
            for weight, signal in zip(self.weights, signals, strict=True)
        )
        if score > Fraction(str(self.positive_threshold)):
            return Signal.BUY
        if score < Fraction(str(self.negative_threshold)):
            return Signal.SELL
        return Signal.HOLD


@dataclass(frozen=True, slots=True)
class CompositeStrategy:
    strategies: tuple[Strategy, ...]
    policy: CombinationPolicy

    def __post_init__(self) -> None:
        object.__setattr__(self, "strategies", tuple(self.strategies))
        if len(self.strategies) < 2:
            raise ValueError("a composite requires at least two strategies")
        if isinstance(self.policy, WeightedPolicy) and len(self.policy.weights) != len(
            self.strategies
        ):
            raise ValueError("weighted composites require one weight per strategy")

    def analyze(self, context: StrategyContext) -> Signal:
        return self.policy.combine(tuple(s.analyze(context) for s in self.strategies))
