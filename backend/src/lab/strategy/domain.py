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
    high: float
    low: float
    close: float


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
        object.__setattr__(self, "candles", tuple(self.candles))
        if self.indicators is not None:
            object.__setattr__(self, "indicators", MappingProxyType(dict(self.indicators)))


class Strategy(Protocol):
    def analyze(self, context: StrategyContext) -> Signal: ...


def closes(context: StrategyContext) -> tuple[float, ...] | None:
    values: list[float] = []
    for candle in context.candles:
        value = getattr(candle, "close", None)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            return None
        values.append(value)
    return tuple(values)
