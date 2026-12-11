"""PostgreSQL candle storage and complete historical range retrieval."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from psycopg import Connection, connect

from lab.config import database_url
from lab.market.aggregation import aggregate_candles, interval_start
from lab.market.history import select_complete_range
from lab.market.models import Candle
from lab.market.scope import TIMEFRAME_MINUTES, validate_market_request

_MINUTE = timedelta(minutes=1)


def load_history(symbol: str, timeframe: str, start: datetime, end: datetime) -> list[Candle]:
    with connect(database_url(), connect_timeout=2) as connection:
        return CandleRepository(connection).history(symbol, timeframe, start, end)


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
        return select_complete_range(
            self._range(symbol, timeframe, start, end), timeframe, start, end
        )

    def last_closed_minute(self, symbol: str) -> datetime | None:
        row = self._connection.execute(
            "SELECT max(open_time) FROM candles "
            "WHERE symbol = %s AND timeframe = '1m' AND is_final",
            (symbol,),
        ).fetchone()
        return row[0] if row and isinstance(row[0], datetime) else None

    def apply_live(self, candles: Sequence[Candle]) -> list[Candle]:
        first = candles[0]
        start = interval_start(first.open_time, TIMEFRAME_MINUTES["4h"])
        window: list[Candle] = []
        for previous in self._range(first.symbol, "1m", start, first.open_time - _MINUTE):
            if not previous.is_final or (
                window and window[-1].open_time + _MINUTE != previous.open_time
            ):
                window.clear()
            if previous.is_final:
                window.append(previous)

        updates: list[Candle] = []
        for candle in candles:
            if interval_start(candle.open_time, TIMEFRAME_MINUTES["4h"]) != start:
                start = candle.open_time
                window.clear()
            window.append(candle)
            current = [candle]
            for timeframe, minutes in TIMEFRAME_MINUTES.items():
                if timeframe != "1m":
                    count = (candle.open_time.hour * 60 + candle.open_time.minute) % minutes + 1
                    current.append(aggregate_candles(window[-count:], timeframe=timeframe))
            if candle.is_final:
                for update in current:
                    self.upsert(update)
            updates.extend(current)
        return updates

    def _range(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> list[Candle]:
        rows = self._connection.execute(
            """
            SELECT symbol, timeframe, open_time, open, high, low, close, volume, is_final
            FROM candles WHERE symbol = %s AND timeframe = %s
              AND open_time >= %s AND open_time <= %s
            ORDER BY open_time
            """,
            (symbol, timeframe, start, end),
        ).fetchall()
        return [Candle(*row) for row in rows]
