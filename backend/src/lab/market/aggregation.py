"""Deterministic aggregation of normalized one-minute candles."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from lab.market.models import Candle

_TIMEFRAME_MINUTES = {"5m": 5, "15m": 15, "1h": 60, "4h": 240}
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def aggregate_candles(candles: Sequence[Candle], *, timeframe: str) -> Candle:
    """Aggregate consecutive 1m candles in one target interval.

    A partial or not-yet-final interval is returned with ``is_final=False``.
    Missing volume is propagated instead of being treated as zero.
    """
    try:
        interval_minutes = _TIMEFRAME_MINUTES[timeframe]
    except KeyError as error:
        raise ValueError(f"unsupported aggregate timeframe: {timeframe}") from error
    if not candles:
        raise ValueError("at least one source candle is required")

    ordered = sorted(candles, key=lambda candle: candle.open_time)
    first = ordered[0]
    if any(candle.symbol != first.symbol for candle in ordered):
        raise ValueError("source candles must have the same symbol")
    if any(candle.timeframe != "1m" for candle in ordered):
        raise ValueError("source candles must use 1m timeframe")
    if ordered != list(candles):
        raise ValueError("source candles must be ordered by open_time")

    interval_start = _interval_start(first.open_time, interval_minutes)
    if any(
        _interval_start(candle.open_time, interval_minutes) != interval_start for candle in ordered
    ):
        raise ValueError("source candles must belong to one aggregate interval")
    for previous, current in zip(ordered, ordered[1:], strict=False):
        if current.open_time - previous.open_time != timedelta(minutes=1):
            raise ValueError("source candles must be contiguous")

    volumes = [candle.volume for candle in ordered]
    present_volumes = [volume for volume in volumes if volume is not None]
    volume = sum(present_volumes, Decimal(0)) if len(present_volumes) == len(volumes) else None
    is_final = (
        len(ordered) == interval_minutes
        and all(candle.is_final for candle in ordered)
        and ordered[0].open_time == interval_start
    )
    return Candle(
        symbol=first.symbol,
        timeframe=timeframe,
        open_time=interval_start,
        open=first.open,
        high=max(candle.high for candle in ordered),
        low=min(candle.low for candle in ordered),
        close=ordered[-1].close,
        volume=volume,
        is_final=is_final,
    )


def _interval_start(open_time: datetime, interval_minutes: int) -> datetime:
    if open_time.tzinfo is None or open_time.utcoffset() is None:
        raise ValueError("candle open_time must be timezone-aware")
    utc_open_time = open_time.astimezone(UTC)
    elapsed_minutes = int((utc_open_time - _EPOCH).total_seconds() // 60)
    aligned_minutes = elapsed_minutes - elapsed_minutes % interval_minutes
    return _EPOCH + timedelta(minutes=aligned_minutes)
