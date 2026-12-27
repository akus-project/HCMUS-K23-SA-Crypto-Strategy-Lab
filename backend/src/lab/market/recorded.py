"""Recorded-format market payload adapter with canonical normalization."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

from lab.market.models import Candle
from lab.market.scope import SUPPORTED_SYMBOLS, TIMEFRAME_MINUTES


def _parse_decimal(value: object, name: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"invalid {name} value")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"invalid {name} value") from error
    if not parsed.is_finite():
        raise ValueError(f"{name} must be finite")
    return parsed


def _parse_open_time(payload: Mapping[str, object], timeframe: str) -> datetime:
    unit = payload.get("timestamp_unit", "iso8601")
    raw_ts = payload.get("timestamp")
    if unit == "ms":
        if type(raw_ts) is not int or raw_ts < 0:
            raise ValueError("ms timestamp must be a nonnegative integer")
        if raw_ts % 1000 != 0:
            raise ValueError("ms timestamp must align to whole seconds")
        open_time = datetime.fromtimestamp(raw_ts // 1000, UTC)
    elif unit == "s":
        if type(raw_ts) is not int or raw_ts < 0:
            raise ValueError("s timestamp must be a nonnegative integer")
        open_time = datetime.fromtimestamp(raw_ts, UTC)
    elif unit == "iso8601":
        if not isinstance(raw_ts, str):
            raise ValueError("iso8601 timestamp must be a string")
        try:
            parsed = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("invalid iso8601 timestamp") from error
        if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
            raise ValueError("timestamp must be timezone-aware UTC")
        open_time = parsed.astimezone(UTC)
    else:
        raise ValueError(f"unsupported timestamp unit: {unit!r}")

    step_seconds = TIMEFRAME_MINUTES[timeframe] * 60
    if int(open_time.timestamp()) % step_seconds != 0 or open_time.microsecond != 0:
        raise ValueError("candle timestamp is not aligned to timeframe")
    return open_time


def _parse_finality(payload: Mapping[str, object]) -> bool:
    has_status = "status" in payload
    has_flag = "is_final" in payload
    if not has_status and not has_flag:
        raise ValueError("candle finality is required")
    status_final: bool | None = None
    if has_status:
        status = payload["status"]
        if status == "final":
            status_final = True
        elif status == "open":
            status_final = False
        else:
            raise ValueError(f"unsupported candle status: {status!r}")
    flag_final: bool | None = None
    if has_flag:
        raw_flag = payload["is_final"]
        if type(raw_flag) is not bool:
            raise ValueError("is_final must be a boolean")
        flag_final = raw_flag
    if status_final is not None and flag_final is not None and status_final != flag_final:
        raise ValueError("contradictory candle finality")
    return flag_final if flag_final is not None else bool(status_final)


def normalize_recorded_candles(payloads: Sequence[Mapping[str, object]]) -> list[Candle]:
    """Normalize recorded market payloads into sorted, deduplicated final Candles."""
    by_key: dict[tuple[str, str, datetime], Candle] = {}
    for payload in payloads:
        symbol = payload.get("symbol")
        timeframe = payload.get("timeframe")
        if not isinstance(symbol, str) or symbol not in SUPPORTED_SYMBOLS:
            raise ValueError(f"unsupported symbol: {symbol!r}")
        if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_MINUTES:
            raise ValueError(f"unsupported timeframe: {timeframe!r}")

        open_time = _parse_open_time(payload, timeframe)
        open_price = _parse_decimal(payload.get("open"), "open")
        high_price = _parse_decimal(payload.get("high"), "high")
        low_price = _parse_decimal(payload.get("low"), "low")
        close_price = _parse_decimal(payload.get("close"), "close")
        raw_volume = payload.get("volume")
        volume = _parse_decimal(raw_volume, "volume") if raw_volume is not None else None
        if volume is not None and volume < 0:
            raise ValueError("volume must be nonnegative")
        if not (
            0
            < low_price
            <= min(open_price, close_price)
            <= max(open_price, close_price)
            <= high_price
        ):
            raise ValueError("invalid OHLC values")
        is_final = _parse_finality(payload)

        candle = Candle(
            symbol=symbol,
            timeframe=timeframe,
            open_time=open_time,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume,
            is_final=is_final,
        )
        key = (symbol, timeframe, open_time)
        existing = by_key.get(key)
        if existing is not None and existing.is_final:
            if candle.is_final and existing != candle:
                raise ValueError("conflicting duplicate final candle")
            continue
        by_key[key] = candle

    return [
        by_key[key]
        for key in sorted(by_key)
        if by_key[key].is_final
    ]
