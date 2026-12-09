"""Closed, inclusive historical candle selection without partial responses."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from lab.market.models import Candle
from lab.market.scope import TIMEFRAME_MINUTES


def select_complete_range(
    candles: Sequence[Candle], timeframe: str, start: datetime, end: datetime
) -> list[Candle]:
    step = timedelta(minutes=TIMEFRAME_MINUTES[timeframe])
    if start > end or (end - start) % step:
        raise ValueError("range boundaries must be aligned to candle intervals")
    expected = start
    ordered = sorted(candles, key=lambda candle: candle.open_time)
    for candle in ordered:
        if candle.open_time != expected or candle.timeframe != timeframe or not candle.is_final:
            raise ValueError("missing or unfinished candle in requested range")
        expected += step
    if expected != end + step:
        raise ValueError("missing candle in requested range")
    return ordered
