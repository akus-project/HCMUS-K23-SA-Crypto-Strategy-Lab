"""Bounded market ingestion, PostgreSQL recovery, and committed candle delivery."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import datetime, timedelta
from typing import Protocol

from psycopg import Error as DatabaseError
from psycopg import connect

from lab.config import database_url
from lab.market.aggregation import interval_start
from lab.market.history import select_complete_range
from lab.market.models import Candle
from lab.market.persistence import CandleRepository
from lab.market.scope import SUPPORTED_SYMBOLS, TIMEFRAME_MINUTES

logger = logging.getLogger(__name__)
_MINUTE = timedelta(minutes=1)
_BACKFILL_PAGE = timedelta(minutes=999)


class MarketSource(Protocol):
    """Provide normalized candles and report transport failures as OSError."""

    def stream(self) -> AsyncIterator[Candle]: ...

    async def history(self, symbol: str, start: datetime, end: datetime) -> list[Candle]: ...


async def ingest_market(
    source: MarketSource,
    publish: Callable[[Candle], None],
    report_failure: Callable[[str], None],
) -> None:
    queues = {symbol: asyncio.Queue[Candle](maxsize=16) for symbol in sorted(SUPPORTED_SYMBOLS)}
    async with asyncio.TaskGroup() as tasks:
        for symbol, queue in queues.items():
            tasks.create_task(_ingest_symbol(symbol, queue, source, publish, report_failure))

        delay = 0.25
        while True:
            try:
                async for candle in source.stream():
                    queue = queues[candle.symbol]
                    if queue.full():
                        queue.get_nowait()
                    queue.put_nowait(candle)
                    delay = 0.25
            except OSError:
                logger.warning("market_stream_disconnected")
            else:
                logger.info("market_stream_closed")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 8)


async def _ingest_symbol(
    symbol: str,
    queue: asyncio.Queue[Candle],
    source: MarketSource,
    publish: Callable[[Candle], None],
    report_failure: Callable[[str], None],
) -> None:
    latest: datetime | None = None
    previous: Candle | None = None
    while True:
        candle = await queue.get()
        if candle == previous:
            continue
        try:
            if latest is None:
                latest = await asyncio.to_thread(_last_closed_minute, symbol)
            if latest is not None and candle.open_time <= latest:
                continue
            start = (
                latest + _MINUTE
                if latest is not None
                else interval_start(candle.open_time, TIMEFRAME_MINUTES["4h"])
            )
            while start < candle.open_time:
                end = min(start + _BACKFILL_PAGE, candle.open_time - _MINUTE)
                history = select_complete_range(
                    await source.history(symbol, start, end), "1m", start, end
                )
                for update in await asyncio.to_thread(_apply_live, history):
                    publish(update)
                latest = end
                start = end + _MINUTE
            for update in await asyncio.to_thread(_apply_live, (candle,)):
                publish(update)
            if candle.is_final:
                latest = candle.open_time
            previous = candle
        except (DatabaseError, OSError, ValueError):
            logger.warning("market_symbol_update_failed symbol=%s", symbol)
            report_failure(symbol)


def _last_closed_minute(symbol: str) -> datetime | None:
    with connect(database_url(), connect_timeout=2) as connection:
        return CandleRepository(connection).last_closed_minute(symbol)


def _apply_live(candles: Sequence[Candle]) -> list[Candle]:
    with connect(database_url(), connect_timeout=2) as connection:
        return CandleRepository(connection).apply_live(candles)
