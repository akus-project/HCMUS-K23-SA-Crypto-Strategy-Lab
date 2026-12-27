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


def test_recorded_adapter_matches_binance_hash_and_backtest_inputs() -> None:
    from lab.backtest.engine import simulate
    from lab.backtest.experiments import dataset_hash
    from lab.market import Candle, normalize_recorded_candles
    from lab.strategy import MovingAverageStrategy

    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    t1 = datetime(2026, 1, 1, 0, 1, tzinfo=UTC)
    t2 = datetime(2026, 1, 1, 0, 2, tzinfo=UTC)

    canonical = [
        Candle(
            "BTCUSDT",
            "1m",
            t0,
            Decimal("100"),
            Decimal("102"),
            Decimal("99"),
            Decimal("101"),
            None,
            True,
        ),
        Candle(
            "BTCUSDT",
            "1m",
            t1,
            Decimal("101"),
            Decimal("105"),
            Decimal("100"),
            Decimal("104"),
            Decimal("5.5"),
            True,
        ),
        Candle(
            "BTCUSDT",
            "1m",
            t2,
            Decimal("104"),
            Decimal("106"),
            Decimal("103"),
            Decimal("105"),
            Decimal("3.0"),
            True,
        ),
    ]

    recorded_payloads = [
        {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "timestamp": int(t0.timestamp()),
            "timestamp_unit": "s",
            "open": "100",
            "high": "101",
            "low": "99",
            "close": "100",
            "volume": None,
            "status": "open",
        },
        {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "timestamp": int(t0.timestamp() * 1000),
            "timestamp_unit": "ms",
            "open": "100",
            "high": "102",
            "low": "99",
            "close": "101",
            "volume": None,
            "status": "final",
            "is_final": True,
        },
        {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "timestamp": "2026-01-01T00:01:00Z",
            "timestamp_unit": "iso8601",
            "open": "101",
            "high": "105",
            "low": "100",
            "close": "104",
            "volume": "5.5",
            "is_final": True,
        },
        # Exact duplicate final candle is deduplicated.
        {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "timestamp": "2026-01-01T00:01:00Z",
            "timestamp_unit": "iso8601",
            "open": "101",
            "high": "105",
            "low": "100",
            "close": "104",
            "volume": "5.5",
            "is_final": True,
        },
        {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "timestamp": "2026-01-01T00:02:00+00:00",
            "open": "104",
            "high": "106",
            "low": "103",
            "close": "105",
            "volume": "3.0",
            "status": "final",
        },
    ]

    normalized = normalize_recorded_candles(recorded_payloads)
    assert normalized == canonical
    assert dataset_hash(normalized) == dataset_hash(canonical)

    strategy = MovingAverageStrategy(fast_window=1, slow_window=2)
    assert simulate(
        normalized, strategy, initial_equity=1000.0, fees_bps=0.0, slippage_bps=0.0
    ) == simulate(canonical, strategy, initial_equity=1000.0, fees_bps=0.0, slippage_bps=0.0)


@pytest.mark.parametrize(
    ("bad_payload", "match"),
    [
        (
            {
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "timestamp": 1767225600,
                "timestamp_unit": "ns",
                "open": "100",
                "high": "101",
                "low": "99",
                "close": "100",
                "is_final": True,
            },
            "timestamp unit",
        ),
        (
            {
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "timestamp": "2026-01-01T00:00:00Z",
                "open": "100",
                "high": "99",
                "low": "98",
                "close": "100",
                "is_final": True,
            },
            "OHLC",
        ),
        (
            {
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "timestamp": "2026-01-01T00:00:00Z",
                "open": "100",
                "high": "101",
                "low": "99",
                "close": "100",
                "status": "open",
                "is_final": True,
            },
            "contradictory",
        ),
    ],
)
def test_recorded_adapter_rejects_invalid_units_ohlc_and_finality(
    bad_payload: dict[str, object], match: str
) -> None:
    from lab.market import normalize_recorded_candles

    with pytest.raises(ValueError, match=match):
        normalize_recorded_candles([bad_payload])
