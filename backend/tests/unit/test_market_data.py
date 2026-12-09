from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

import lab.market as market


def test_supported_market_scope_accepts_only_configured_symbols_and_timeframes() -> None:
    validate_request = getattr(market, "validate_market_request", None)
    assert callable(validate_request), "lab.market.validate_market_request must be implemented"

    validate_request(
        "BTCUSDT", "5m", datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)
    )
    validate_request(
        "ETHUSDT", "4h", datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)
    )

    with pytest.raises(ValueError, match="symbol"):
        validate_request(
            "XRPUSDT", "5m", datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)
        )
    with pytest.raises(ValueError, match="timeframe"):
        validate_request(
            "BTCUSDT", "2m", datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)
        )


def test_market_request_rejects_invalid_or_timezone_naive_range() -> None:
    validate_request = getattr(market, "validate_market_request", None)
    assert callable(validate_request), "lab.market.validate_market_request must be implemented"
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = start + timedelta(minutes=5)

    with pytest.raises(ValueError, match="start must be before or equal to end"):
        validate_request("BTCUSDT", "5m", end, start)
    with pytest.raises(ValueError, match="timezone-aware"):
        validate_request("BTCUSDT", "5m", datetime(2026, 1, 1), end)


def _candle(index: int, volume: Decimal | None) -> SimpleNamespace:
    return SimpleNamespace(
        symbol="BTCUSDT",
        timeframe="1m",
        open_time=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=index),
        open=Decimal("10") + index,
        high=Decimal("12") + index,
        low=Decimal("9") + index,
        close=Decimal("11") + index,
        volume=volume,
        is_final=True,
    )


def _aggregate(candles: list[Any], timeframe: str = "5m") -> Any:
    aggregate_candles = getattr(market, "aggregate_candles", None)
    assert callable(aggregate_candles), "lab.market.aggregate_candles must be implemented"
    return aggregate_candles(candles, timeframe=timeframe)


def test_five_minute_aggregate_uses_first_max_min_last_and_summed_volume() -> None:
    result = _aggregate([_candle(index, Decimal("2")) for index in range(5)])

    assert result.open_time == datetime(2026, 1, 1, tzinfo=UTC)
    assert result.open == Decimal("10")
    assert result.high == Decimal("16")
    assert result.low == Decimal("9")
    assert result.close == Decimal("15")
    assert result.volume == Decimal("10")
    assert result.is_final is True


def test_aggregate_volume_is_null_when_any_source_volume_is_missing() -> None:
    result = _aggregate(
        [_candle(index, None if index == 2 else Decimal("2")) for index in range(5)]
    )

    assert result.volume is None


def test_partial_aggregate_remains_open() -> None:
    result = _aggregate([_candle(index, Decimal("2")) for index in range(3)])

    assert result.is_final is False


@pytest.mark.parametrize(("timeframe", "count"), [("5m", 5), ("15m", 15), ("1h", 60), ("4h", 240)])
def test_supported_aggregate_intervals_close_only_when_complete(timeframe: str, count: int) -> None:
    full = _aggregate([_candle(index, Decimal("1")) for index in range(count)], timeframe)
    partial = _aggregate([_candle(index, Decimal("1")) for index in range(count - 1)], timeframe)
    assert full.timeframe == timeframe
    assert full.is_final
    assert full.volume == count
    assert not partial.is_final


def test_aggregate_rejects_non_contiguous_source_candles() -> None:
    candles = [_candle(index, Decimal("2")) for index in (0, 1, 3, 4)]

    with pytest.raises(ValueError, match="contiguous"):
        _aggregate(candles)


def test_historical_range_includes_both_boundaries_and_rejects_a_gap() -> None:
    select_range = getattr(market, "select_complete_range", None)
    assert callable(select_range), "historical range selection must be implemented"
    candles = [_candle(index, None) for index in (0, 1, 2)]
    assert select_range(candles, "1m", candles[0].open_time, candles[-1].open_time) == candles
    with pytest.raises(ValueError, match="missing"):
        select_range(candles[::2], "1m", candles[0].open_time, candles[-1].open_time)
    with pytest.raises(ValueError, match="aligned"):
        select_range(
            candles, "5m", candles[0].open_time + timedelta(minutes=1), candles[-1].open_time
        )
