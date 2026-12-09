from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import psycopg
import pytest

from lab.api import app
from lab.market import Candle
from lab.market.persistence import CandleRepository


def test_market_candles_table_has_nullable_volume_and_context_key() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        columns = connection.execute(
            """
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = 'candles'
            """
        ).fetchall()
        primary_key = connection.execute(
            """
            SELECT array_agg(attribute.attname ORDER BY key_column.ordinality)
            FROM pg_constraint AS constraint_row
            JOIN unnest(constraint_row.conkey) WITH ORDINALITY AS key_column(attnum, ordinality)
              ON true
            JOIN pg_attribute AS attribute
              ON attribute.attrelid = constraint_row.conrelid
             AND attribute.attnum = key_column.attnum
            WHERE constraint_row.conrelid = 'candles'::regclass
              AND constraint_row.contype = 'p'
            """
        ).fetchone()[0]

    assert dict(columns)["volume"] == "YES"
    assert primary_key == ["symbol", "timeframe", "open_time"]


def test_history_persists_nullable_volume_and_rejects_missing_interval() -> None:
    start = datetime(2026, 4, 1, tzinfo=UTC)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        candles = [
            Candle(
                "BTCUSDT",
                "1m",
                start + timedelta(minutes=i),
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                None,
                True,
            )
            for i in range(3)
        ]
        for candle in candles:
            repository.upsert(candle)
        assert repository.history("BTCUSDT", "1m", start, start + timedelta(minutes=2)) == candles
        with pytest.raises(ValueError, match="missing"):
            repository.history("BTCUSDT", "1m", start, start + timedelta(minutes=3))


@pytest.mark.asyncio
async def test_historical_api_includes_boundaries_and_does_not_return_partial_data() -> None:
    start = datetime(2026, 5, 1, tzinfo=UTC)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repo = CandleRepository(connection)
        for minute in (0, 1):
            repo.upsert(
                Candle(
                    "ETHUSDT",
                    "1m",
                    start + timedelta(minutes=minute),
                    Decimal("10"),
                    Decimal("11"),
                    Decimal("9"),
                    Decimal("10"),
                    None,
                    True,
                )
            )
    transport = httpx.ASGITransport(app=app)
    params = {
        "symbol": "ETHUSDT",
        "timeframe": "1m",
        "start": start.isoformat(),
        "end": (start + timedelta(minutes=1)).isoformat(),
    }
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        complete = await client.get("/api/candles", params=params)
        missing = await client.get(
            "/api/candles",
            params={**params, "end": (start + timedelta(minutes=2)).isoformat()},
        )
    assert complete.status_code == 200
    assert [datetime.fromisoformat(row["open_time"]) for row in complete.json()] == [
        start,
        start + timedelta(minutes=1),
    ]
    assert [row["volume"] for row in complete.json()] == [None, None]
    assert missing.status_code == 400
    assert "missing" in missing.json()["detail"]
