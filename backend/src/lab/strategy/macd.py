"""MACD strategy with declared indicator inputs."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from statistics import fmean

from lab.strategy.domain import Signal, StrategyContext, closes
from lab.strategy.indicators import IndicatorSpec


def _positive_integer(name: str, value: int) -> None:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def compute_macd_series(
    values: Sequence[float], fast_period: int, slow_period: int, signal_period: int
) -> tuple[tuple[float, float] | None, ...]:
    """Compute causal (macd, signal) pairs for each index; None during warmup."""
    _positive_integer("fast_period", fast_period)
    _positive_integer("slow_period", slow_period)
    _positive_integer("signal_period", signal_period)
    if fast_period >= slow_period:
        raise ValueError("fast_period must be less than slow_period")

    count = len(values)
    result: list[tuple[float, float] | None] = [None] * count
    if count < slow_period + signal_period - 1:
        return tuple(result)

    fast_k = 2.0 / (fast_period + 1)
    slow_k = 2.0 / (slow_period + 1)
    sig_k = 2.0 / (signal_period + 1)

    fast_ema = fmean(values[:fast_period])
    for index in range(fast_period, slow_period - 1):
        fast_ema = values[index] * fast_k + fast_ema * (1.0 - fast_k)

    slow_ema = fmean(values[:slow_period])
    if slow_period - 1 >= fast_period:
        fast_ema = values[slow_period - 1] * fast_k + fast_ema * (1.0 - fast_k)

    macd_values: list[float] = [fast_ema - slow_ema]
    for index in range(slow_period, count):
        price = values[index]
        fast_ema = price * fast_k + fast_ema * (1.0 - fast_k)
        slow_ema = price * slow_k + slow_ema * (1.0 - slow_k)
        macd_values.append(fast_ema - slow_ema)

    signal_ema = fmean(macd_values[:signal_period])
    warmup = slow_period + signal_period - 2
    result[warmup] = (macd_values[signal_period - 1], signal_ema)
    for offset in range(signal_period, len(macd_values)):
        macd_val = macd_values[offset]
        signal_ema = macd_val * sig_k + signal_ema * (1.0 - sig_k)
        result[slow_period - 1 + offset] = (macd_val, signal_ema)
    return tuple(result)


@dataclass(frozen=True, slots=True)
class MacdStrategy:
    fast_period: int = 12
    slow_period: int = 26
    signal_period: int = 9

    def __post_init__(self) -> None:
        _positive_integer("fast_period", self.fast_period)
        _positive_integer("slow_period", self.slow_period)
        _positive_integer("signal_period", self.signal_period)
        if self.fast_period >= self.slow_period:
            raise ValueError("fast_period must be less than slow_period")

    def indicator_specs(self) -> tuple[IndicatorSpec, ...]:
        prefix = f"macd:{self.fast_period}:{self.slow_period}:{self.signal_period}"
        return (
            IndicatorSpec(
                kind="macd",
                params=(
                    ("fast_period", self.fast_period),
                    ("slow_period", self.slow_period),
                    ("signal_period", self.signal_period),
                ),
                warmup=self.slow_period + self.signal_period - 2,
                output_keys=(f"{prefix}:macd", f"{prefix}:signal"),
            ),
        )

    def analyze(self, context: StrategyContext) -> Signal:
        prefix = f"macd:{self.fast_period}:{self.slow_period}:{self.signal_period}"
        macd_key = f"{prefix}:macd"
        signal_key = f"{prefix}:signal"
        indicators = context.indicators
        if indicators is not None:
            if macd_key in indicators and signal_key in indicators:
                macd_raw = indicators[macd_key]
                signal_raw = indicators[signal_key]
                if (
                    isinstance(macd_raw, bool)
                    or isinstance(signal_raw, bool)
                    or not isinstance(macd_raw, (int, float))
                    or not isinstance(signal_raw, (int, float))
                    or not (isfinite(macd_raw) and isfinite(signal_raw))
                ):
                    return Signal.HOLD
                macd_val = float(macd_raw)
                signal_val = float(signal_raw)
                return (
                    Signal.BUY
                    if macd_val > signal_val
                    else Signal.SELL
                    if macd_val < signal_val
                    else Signal.HOLD
                )
            return Signal.HOLD

        values = closes(context)
        if values is None or len(values) < self.slow_period + self.signal_period - 1:
            return Signal.HOLD
        series = compute_macd_series(
            values, self.fast_period, self.slow_period, self.signal_period
        )
        latest = series[-1]
        if latest is None:
            return Signal.HOLD
        macd_val, signal_val = latest
        return (
            Signal.BUY
            if macd_val > signal_val
            else Signal.SELL
            if macd_val < signal_val
            else Signal.HOLD
        )
