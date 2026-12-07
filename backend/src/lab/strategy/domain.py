"""Pure contracts and immutable market context for strategy evaluation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from types import MappingProxyType
from typing import Protocol


class Signal(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class Candle(Protocol):
    @property
    def high(self) -> float | None: ...

    @property
    def low(self) -> float | None: ...

    @property
    def close(self) -> float | None: ...


@dataclass(frozen=True, slots=True)
class MarketCandle:
    high: float | None
    low: float | None
    close: float | None


def _finite_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        return None
    return float(value)


@dataclass(frozen=True, slots=True)
class StrategyContext:
    symbol: str
    timeframe: str
    candles: tuple[Candle, ...]
    indicators: Mapping[str, float] | None = None
    sentiment: float | None = None
    position: str | None = None

    def __post_init__(self) -> None:
        if not self.symbol.strip() or not self.timeframe.strip():
            raise ValueError("symbol and timeframe are required")
        object.__setattr__(
            self,
            "candles",
            tuple(
                MarketCandle(
                    _finite_or_none(getattr(candle, "high", None)),
                    _finite_or_none(getattr(candle, "low", None)),
                    _finite_or_none(getattr(candle, "close", None)),
                )
                for candle in self.candles
            ),
        )
        if self.indicators is not None:
            object.__setattr__(self, "indicators", MappingProxyType(dict(self.indicators)))


class Strategy(Protocol):
    def analyze(self, context: StrategyContext) -> Signal: ...


def closes(context: StrategyContext, count: int | None = None) -> tuple[float, ...] | None:
    candles = context.candles if count is None else context.candles[-count:]
    values: list[float] = []
    for candle in candles:
        if candle.close is None:
            return None
        values.append(candle.close)
    return tuple(values)
