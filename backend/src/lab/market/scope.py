"""Supported market symbols, timeframes, and request validation."""

from __future__ import annotations

from datetime import UTC, datetime

SUPPORTED_SYMBOLS = frozenset({"BTCUSDT", "ETHUSDT"})
SUPPORTED_TIMEFRAMES = frozenset({"1m", "5m", "15m", "1h", "4h"})
TIMEFRAME_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "4h": 240}


def validate_market_request(
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
) -> None:
    """Reject market requests outside the configured scope or with invalid bounds."""
    if symbol not in SUPPORTED_SYMBOLS:
        raise ValueError(f"unsupported symbol: {symbol}")
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must be timezone-aware")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("end must be timezone-aware")
    if start > end:
        raise ValueError("start must be before or equal to end")
    for boundary in (start, end):
        utc_boundary = boundary.astimezone(UTC)
        if (
            utc_boundary.second
            or utc_boundary.microsecond
            or ((utc_boundary.hour * 60 + utc_boundary.minute) % TIMEFRAME_MINUTES[timeframe])
        ):
            raise ValueError(f"range boundaries must be aligned to {timeframe} candle opens")
