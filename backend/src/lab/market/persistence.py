"""PostgreSQL candle storage and complete historical range retrieval."""

from __future__ import annotations

from datetime import datetime

from psycopg import Connection

from lab.market.history import select_complete_range
from lab.market.models import Candle
from lab.market.scope import validate_market_request


class CandleRepository:
    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def upsert(self, candle: Candle) -> None:
        self._connection.execute(
            """
            INSERT INTO candles
                (symbol, timeframe, open_time, open, high, low, close, volume, is_final)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (symbol, timeframe, open_time)
            DO UPDATE SET open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
                          close = EXCLUDED.close, volume = EXCLUDED.volume,
                          is_final = EXCLUDED.is_final
            """,
            (
                candle.symbol,
                candle.timeframe,
                candle.open_time,
                candle.open,
                candle.high,
                candle.low,
                candle.close,
                candle.volume,
                candle.is_final,
            ),
        )

    def history(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> list[Candle]:
        validate_market_request(symbol, timeframe, start, end)
        rows = self._connection.execute(
            """
            SELECT symbol, timeframe, open_time, open, high, low, close, volume, is_final
            FROM candles WHERE symbol = %s AND timeframe = %s
              AND open_time >= %s AND open_time <= %s
            ORDER BY open_time
            """,
            (symbol, timeframe, start, end),
        ).fetchall()
        return select_complete_range([Candle(*row) for row in rows], timeframe, start, end)
