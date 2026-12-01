"""Configurable, deterministic built-in strategy implementations."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from statistics import fmean, pstdev

from lab.strategy.domain import Signal, StrategyContext, closes


def _positive_integer(name: str, value: int) -> None:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class MovingAverageStrategy:
    fast_window: int = 9
    slow_window: int = 21

    def __post_init__(self) -> None:
        _positive_integer("fast_window", self.fast_window)
        _positive_integer("slow_window", self.slow_window)
        if self.fast_window >= self.slow_window:
            raise ValueError("fast_window must be less than slow_window")

    def analyze(self, context: StrategyContext) -> Signal:
        values = closes(context)
        if values is None or len(values) < self.slow_window:
            return Signal.HOLD
        fast, slow = fmean(values[-self.fast_window :]), fmean(values[-self.slow_window :])
        return Signal.BUY if fast > slow else Signal.SELL if fast < slow else Signal.HOLD


@dataclass(frozen=True, slots=True)
class RsiStrategy:
    period: int = 14
    oversold: float = 30.0
    overbought: float = 70.0

    def __post_init__(self) -> None:
        _positive_integer("period", self.period)
        if not (isfinite(self.oversold) and isfinite(self.overbought)):
            raise ValueError("RSI thresholds must be finite")
        if not 0 <= self.oversold < self.overbought <= 100:
            raise ValueError("RSI thresholds must satisfy 0 <= oversold < overbought <= 100")

    def analyze(self, context: StrategyContext) -> Signal:
        values = closes(context)
        if values is None or len(values) < self.period + 1:
            return Signal.HOLD
        window = values[-self.period - 1 :]
        changes = [right - left for left, right in zip(window, window[1:], strict=False)]
        gain, loss = fmean([max(x, 0.0) for x in changes]), fmean([max(-x, 0.0) for x in changes])
        if loss == 0:
            rsi = 50.0 if gain == 0 else 100.0
        elif gain == 0:
            rsi = 0.0
        else:
            rsi = 100.0 - 100.0 / (1.0 + gain / loss)
        return (
            Signal.BUY
            if rsi <= self.oversold
            else Signal.SELL
            if rsi >= self.overbought
            else Signal.HOLD
        )


@dataclass(frozen=True, slots=True)
class BollingerBandsStrategy:
    period: int = 20
    standard_deviations: float = 2.0

    def __post_init__(self) -> None:
        _positive_integer("period", self.period)
        if not isfinite(self.standard_deviations) or self.standard_deviations <= 0:
            raise ValueError("standard_deviations must be finite and positive")

    def analyze(self, context: StrategyContext) -> Signal:
        values = closes(context)
        if values is None or len(values) < self.period:
            return Signal.HOLD
        window = values[-self.period :]
        mean, deviation = fmean(window), pstdev(window)
        lower = mean - self.standard_deviations * deviation
        upper = mean + self.standard_deviations * deviation
        price = window[-1]
        if lower == upper:
            return Signal.HOLD
        return Signal.BUY if price <= lower else Signal.SELL if price >= upper else Signal.HOLD


@dataclass(frozen=True, slots=True)
class SupportResistanceStrategy:
    lookback: int = 20

    def __post_init__(self) -> None:
        _positive_integer("lookback", self.lookback)

    def analyze(self, context: StrategyContext) -> Signal:
        if len(context.candles) <= self.lookback:
            return Signal.HOLD
        prior = context.candles[-self.lookback - 1 : -1]
        values = closes(context)
        if values is None:
            return Signal.HOLD
        highs: list[float] = []
        lows: list[float] = []
        for candle in prior:
            high = getattr(candle, "high", None)
            low = getattr(candle, "low", None)
            if (
                isinstance(high, bool)
                or not isinstance(high, (int, float))
                or not isfinite(high)
                or isinstance(low, bool)
                or not isinstance(low, (int, float))
                or not isfinite(low)
            ):
                return Signal.HOLD
            highs.append(float(high))
            lows.append(float(low))
        price = values[-1]
        return (
            Signal.BUY if price > max(highs) else Signal.SELL if price < min(lows) else Signal.HOLD
        )
