"""Bounded dataset/parameter indicator snapshots shared across candidate replays."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import lru_cache
from statistics import fmean, pstdev
from types import MappingProxyType

from lab.market.models import Candle
from lab.strategy.builtins import (
    BollingerBandsStrategy,
    MovingAverageStrategy,
    RsiStrategy,
    SupportResistanceStrategy,
)
from lab.strategy.composite import CompositeStrategy
from lab.strategy.domain import Strategy

IndicatorKey = tuple[str, int, float]


def _keys(strategy: Strategy) -> tuple[IndicatorKey, ...]:
    if isinstance(strategy, CompositeStrategy):
        return tuple(dict.fromkeys(key for child in strategy.strategies for key in _keys(child)))
    if isinstance(strategy, MovingAverageStrategy):
        return (("sma", strategy.fast_window, 0), ("sma", strategy.slow_window, 0))
    if isinstance(strategy, RsiStrategy):
        return (("rsi", strategy.period, 0),)
    if isinstance(strategy, BollingerBandsStrategy):
        return (("bollinger_bands", strategy.period, float(strategy.standard_deviations)),)
    if isinstance(strategy, SupportResistanceStrategy):
        return (("support_resistance", strategy.lookback, 0),)
    return ()


def indicator_snapshots(
    candles: Sequence[Candle], strategy: Strategy
) -> tuple[Mapping[str, float], ...]:
    data = tuple((float(c.high), float(c.low), float(c.close)) for c in candles)
    return _build(data, _keys(strategy))


@lru_cache(maxsize=32)
def _build(
    data: tuple[tuple[float, float, float], ...], keys: tuple[IndicatorKey, ...]
) -> tuple[Mapping[str, float], ...]:
    snapshots: list[Mapping[str, float]] = []
    for index in range(len(data)):
        result: dict[str, float] = {}
        for kind, window, deviation in keys:
            if kind == "sma" and index + 1 >= window:
                result[f"sma:{window}"] = fmean(
                    row[2] for row in data[index + 1 - window : index + 1]
                )
            elif kind == "rsi" and index >= window:
                window_data = data[index - window : index + 1]
                changes = [
                    right[2] - left[2]
                    for left, right in zip(window_data, window_data[1:], strict=False)
                ]
                gain = fmean(max(change, 0) for change in changes)
                loss = fmean(max(-change, 0) for change in changes)
                result[f"rsi:{window}"] = (
                    50.0
                    if gain == loss == 0
                    else 100.0
                    if loss == 0
                    else 0.0
                    if gain == 0
                    else 100.0 - 100.0 / (1.0 + gain / loss)
                )
            elif kind == "bollinger_bands" and index + 1 >= window:
                values = [row[2] for row in data[index + 1 - window : index + 1]]
                mean, standard_deviation = fmean(values), pstdev(values)
                prefix = f"bollinger_bands:{window}:{deviation}"
                result[f"{prefix}:lower"] = mean - deviation * standard_deviation
                result[f"{prefix}:upper"] = mean + deviation * standard_deviation
            elif kind == "support_resistance" and index >= window:
                prior = data[index - window : index]
                result[f"support_resistance:{window}:support"] = min(row[1] for row in prior)
                result[f"support_resistance:{window}:resistance"] = max(row[0] for row in prior)
        snapshots.append(MappingProxyType(result))
    return tuple(snapshots)
