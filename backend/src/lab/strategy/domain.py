"""Pure contracts and immutable market context for strategy evaluation."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import islice
from math import isfinite
from types import MappingProxyType
from typing import Protocol, overload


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


@dataclass(frozen=True, slots=True)
class _CandleHistoryView(Sequence[Candle]):
    """An immutable prefix over the simulation's append-only market-candle list."""

    _source: list[MarketCandle]
    _length: int

    def __len__(self) -> int:
        return self._length

    @overload
    def __getitem__(self, index: int) -> Candle: ...

    @overload
    def __getitem__(
        self, index: slice[int | None, int | None, int | None]
    ) -> tuple[Candle, ...]: ...

    def __getitem__(
        self, index: int | slice[int | None, int | None, int | None]
    ) -> Candle | tuple[Candle, ...]:
        if isinstance(index, slice):
            start, stop, step = index.indices(self._length)
            return tuple(self._source[position] for position in range(start, stop, step))
        if index < 0:
            index += self._length
        if not 0 <= index < self._length:
            raise IndexError(index)
        return self._source[index]

    def __iter__(self) -> Iterator[Candle]:
        return islice(self._source, self._length)


def _finite_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        return None
    return float(value)


@dataclass(frozen=True, slots=True)
class SentimentInput:
    """Declared point-in-time sentiment input state for one decision."""

    available: bool
    score: float | None = None
    as_of_time: str | None = None
    window_seconds: int | None = None
    model_version: str | None = None
    score_mapping_version: str | None = None
    input_hash: str | None = None
    item_count: int = 0
    unavailable_reason: str | None = None

    def __post_init__(self) -> None:
        if type(self.available) is not bool:
            raise ValueError("available must be a boolean")
        if self.window_seconds is not None and (
            type(self.window_seconds) is not int or self.window_seconds < 1
        ):
            raise ValueError("window_seconds must be a positive integer")
        if type(self.item_count) is not int or self.item_count < 0:
            raise ValueError("item_count must be a nonnegative integer")
        if self.available:
            score = _finite_or_none(self.score)
            if score is None or not -1.0 <= score <= 1.0:
                raise ValueError("available sentiment input requires a finite score in [-1, 1]")
            if not self.input_hash:
                raise ValueError("available sentiment input requires an input_hash")
            if self.unavailable_reason is not None:
                raise ValueError("available sentiment input cannot carry an unavailable_reason")
        else:
            if self.score is not None:
                raise ValueError("unavailable sentiment input cannot carry a score")
            if self.input_hash is not None:
                raise ValueError("unavailable sentiment input cannot carry an input_hash")
            if not self.unavailable_reason:
                raise ValueError("unavailable sentiment input requires an unavailable_reason")

    def to_dict(self) -> dict[str, object]:
        return {
            "available": self.available,
            "score": self.score,
            "as_of_time": self.as_of_time,
            "window_seconds": self.window_seconds,
            "model_version": self.model_version,
            "score_mapping_version": self.score_mapping_version,
            "input_hash": self.input_hash,
            "item_count": self.item_count,
            "unavailable_reason": self.unavailable_reason,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, object]) -> SentimentInput:
        available = value.get("available")
        if type(available) is not bool:
            raise ValueError("sentiment input availability must be a boolean")
        score_raw = value.get("score")
        if score_raw is None:
            score = None
        elif isinstance(score_raw, bool) or not isinstance(score_raw, (int, float)):
            raise ValueError("sentiment input score must be a number")
        else:
            score = float(score_raw)
        window_raw = value.get("window_seconds")
        if window_raw is None:
            window = None
        elif type(window_raw) is int:
            window = window_raw
        else:
            raise ValueError("sentiment input window_seconds must be an integer")
        item_count_raw = value.get("item_count", 0)
        if type(item_count_raw) is not int:
            raise ValueError("sentiment input item_count must be an integer")
        return cls(
            available=available,
            score=score,
            as_of_time=(None if value.get("as_of_time") is None else str(value.get("as_of_time"))),
            window_seconds=window,
            model_version=(
                None if value.get("model_version") is None else str(value.get("model_version"))
            ),
            score_mapping_version=(
                None
                if value.get("score_mapping_version") is None
                else str(value.get("score_mapping_version"))
            ),
            input_hash=(None if value.get("input_hash") is None else str(value.get("input_hash"))),
            item_count=item_count_raw,
            unavailable_reason=(
                None
                if value.get("unavailable_reason") is None
                else str(value.get("unavailable_reason"))
            ),
        )


@dataclass(frozen=True, slots=True)
class StrategyContext:
    symbol: str
    timeframe: str
    candles: Sequence[Candle]
    indicators: Mapping[str, float] | None = None
    sentiment: float | None = None
    sentiment_input: SentimentInput | None = None
    position: str | None = None

    def __post_init__(self) -> None:
        if not self.symbol.strip() or not self.timeframe.strip():
            raise ValueError("symbol and timeframe are required")
        if self.sentiment_input is not None and not isinstance(
            self.sentiment_input, SentimentInput
        ):
            raise ValueError("sentiment_input must be a SentimentInput")
        if not isinstance(self.candles, _CandleHistoryView):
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
