"""Configurable, deterministic built-in strategy implementations."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from statistics import fmean, pstdev

from lab.strategy.domain import Signal, StrategyContext, closes
from lab.strategy.indicators import IndicatorSpec


def _cached(context: StrategyContext, *keys: str) -> tuple[bool, tuple[float, ...] | None]:
    indicators = context.indicators
    if indicators is None:
        return False, None
    present = tuple(key for key in keys if key in indicators)
    values = tuple(indicators[key] for key in present)
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value)
        for value in values
    ):
        return True, None
    if len(present) != len(keys):
        return False, None
    return True, tuple(float(value) for value in values)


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

    def indicator_specs(self) -> tuple[IndicatorSpec, ...]:
        return (
            IndicatorSpec(
                kind="sma",
                params=(("window", self.fast_window),),
                warmup=self.fast_window - 1,
                output_keys=(f"sma:{self.fast_window}",),
            ),
            IndicatorSpec(
                kind="sma",
                params=(("window", self.slow_window),),
                warmup=self.slow_window - 1,
                output_keys=(f"sma:{self.slow_window}",),
            ),
        )

    def analyze(self, context: StrategyContext) -> Signal:
        found, cached = _cached(context, f"sma:{self.fast_window}", f"sma:{self.slow_window}")
        if found:
            if cached is None:
                return Signal.HOLD
            fast, slow = cached
        else:
            values = closes(context, self.slow_window)
            if values is None or len(values) < self.slow_window:
                return Signal.HOLD
            fast = fmean(values[-self.fast_window :])
            slow = fmean(values[-self.slow_window :])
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

    def indicator_specs(self) -> tuple[IndicatorSpec, ...]:
        return (
            IndicatorSpec(
                kind="rsi",
                params=(("period", self.period),),
                warmup=self.period,
                output_keys=(f"rsi:{self.period}",),
            ),
        )

    def analyze(self, context: StrategyContext) -> Signal:
        found, cached = _cached(context, f"rsi:{self.period}")
        if found:
            if cached is None or not 0 <= cached[0] <= 100:
                return Signal.HOLD
            rsi = cached[0]
        else:
            values = closes(context, self.period + 1)
            if values is None or len(values) < self.period + 1:
                return Signal.HOLD
            window = values[-self.period - 1 :]
            changes = [right - left for left, right in zip(window, window[1:], strict=False)]
            gain, loss = (
                fmean([max(x, 0.0) for x in changes]),
                fmean([max(-x, 0.0) for x in changes]),
            )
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

    def indicator_specs(self) -> tuple[IndicatorSpec, ...]:
        deviation = float(self.standard_deviations)
        prefix = f"bollinger_bands:{self.period}:{deviation}"
        return (
            IndicatorSpec(
                kind="bollinger_bands",
                params=(("period", self.period), ("standard_deviations", deviation)),
                warmup=self.period - 1,
                output_keys=(f"{prefix}:lower", f"{prefix}:upper"),
            ),
        )

    def analyze(self, context: StrategyContext) -> Signal:
        key = f"bollinger_bands:{self.period}:{float(self.standard_deviations)}"
        found, cached = _cached(context, f"{key}:lower", f"{key}:upper")
        if found:
            if cached is None or cached[0] > cached[1]:
                return Signal.HOLD
            lower, upper = cached
            price_value = context.candles[-1].close if context.candles else None
            if price_value is None:
                return Signal.HOLD
            price = price_value
        else:
            values = closes(context, self.period)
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

    def indicator_specs(self) -> tuple[IndicatorSpec, ...]:
        return (
            IndicatorSpec(
                kind="support_resistance",
                params=(("lookback", self.lookback),),
                warmup=self.lookback,
                output_keys=(
                    f"support_resistance:{self.lookback}:support",
                    f"support_resistance:{self.lookback}:resistance",
                ),
            ),
        )

    def analyze(self, context: StrategyContext) -> Signal:
        found, cached = _cached(
            context,
            f"support_resistance:{self.lookback}:support",
            f"support_resistance:{self.lookback}:resistance",
        )
        if found:
            if cached is None or cached[0] > cached[1] or not context.candles:
                return Signal.HOLD
            support, resistance = cached
        else:
            if len(context.candles) <= self.lookback:
                return Signal.HOLD
            prior = context.candles[-self.lookback - 1 : -1]
            highs: list[float] = []
            lows: list[float] = []
            for candle in prior:
                if candle.high is None or candle.low is None:
                    return Signal.HOLD
                highs.append(candle.high)
                lows.append(candle.low)
            support, resistance = min(lows), max(highs)
        price = context.candles[-1].close
        if price is None:
            return Signal.HOLD
        return Signal.BUY if price > resistance else Signal.SELL if price < support else Signal.HOLD
