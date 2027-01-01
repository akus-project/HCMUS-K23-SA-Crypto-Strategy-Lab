from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from socket import socket
from time import monotonic

import psycopg
import pytest
import uvicorn
from websockets.asyncio.client import connect

from lab.api import app
from lab.market.aggregation import interval_start
from lab.market.models import Candle
from lab.market.persistence import CandleRepository

_SYMBOLS = ("BTCUSDT", "ETHUSDT")


def candle(start: datetime, symbol: str, minute: int, *, final: bool = True) -> Candle:
    return Candle(
        symbol,
        "1m",
        start + timedelta(minutes=minute),
        Decimal(10),
        Decimal(20),
        Decimal(9),
        Decimal(10 + minute),
        None if minute == 2 else Decimal(1),
        final,
    )


@pytest.fixture
def replay_start() -> Iterator[datetime]:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repo = CandleRepository(connection)
        latest = [repo.last_closed_minute(symbol) for symbol in _SYMBOLS]
        start = datetime.now(UTC)
        start = max(start, *(value or start for value in latest))
        start = interval_start(start, 240) + timedelta(hours=4)
        for symbol in _SYMBOLS:
            repo.upsert(candle(start, symbol, 0))
    try:
        yield start
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute(
                "DELETE FROM candles WHERE symbol IN (%s, %s) AND open_time BETWEEN %s AND %s",
                (*_SYMBOLS, start, start + timedelta(minutes=5)),
            )


class RecordedMarketSource:
    def __init__(self, start: datetime) -> None:
        self.start = start
        self.incoming: asyncio.Queue[Candle | None] = asyncio.Queue()
        self.eth_recovery = asyncio.Event()
        self.eth_release = asyncio.Event()
        self.connections = 0
        self.eth_failures = 0

    async def stream(self) -> AsyncIterator[Candle]:
        self.connections += 1
        while (item := await self.incoming.get()) is not None:
            yield item

    async def history(self, symbol: str, start: datetime, end: datetime) -> list[Candle]:
        if symbol == "ETHUSDT":
            if self.eth_failures == 0:
                self.eth_failures += 1
                raise OSError("recorded ETHUSDT recovery failure")
            self.eth_recovery.set()
            await self.eth_release.wait()
        first = int((start - self.start).total_seconds() // 60)
        last = int((end - self.start).total_seconds() // 60)
        return [candle(self.start, symbol, minute) for minute in range(first, last + 1)]


@asynccontextmanager
async def serve_api() -> AsyncIterator[str]:
    with socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, lifespan="on", log_config=None))
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            while not server.started:
                if serving.done():
                    await serving
                    pytest.fail("API exited before it started")
                await asyncio.sleep(0)
            yield f"ws://127.0.0.1:{port}/ws"
        finally:
            server.should_exit = True
            try:
                async with asyncio.timeout(2):
                    await serving
            finally:
                serving.cancel()


@pytest.mark.asyncio
async def test_live_stream_backfills_and_broadcasts_each_final_once(
    replay_start: datetime,
    monkeypatch: pytest.MonkeyPatch,
    record_property,
) -> None:
    source = RecordedMarketSource(replay_start)
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.setattr(app.state, "trusted_demo_launcher", True, raising=False)
    monkeypatch.setattr("lab.api.BinanceMarketSource", lambda _client: source)

    async with asyncio.timeout(8), serve_api() as url, connect(url) as stream:
        for symbol, timeframe in [("BTCUSDT", "1m"), ("BTCUSDT", "5m"), ("ETHUSDT", "1m")]:
            await stream.send(
                json.dumps(
                    {
                        "action": "subscribe",
                        "topic": "candle",
                        "symbol": symbol,
                        "timeframe": timeframe,
                    }
                )
            )
            assert json.loads(await stream.recv())["type"] == "subscribed"
        await stream.send(
            json.dumps(
                {
                    "action": "subscribe",
                    "topic": "candle",
                    "symbol": "XRPUSDT",
                    "timeframe": "1m",
                }
            )
        )
        assert json.loads(await stream.recv())["code"] == "invalid_subscription"

        source.incoming.put_nowait(candle(replay_start, "BTCUSDT", 1, final=False))
        assert json.loads(await stream.recv())["candle"]["is_final"] is False
        assert json.loads(await stream.recv())["candle"]["is_final"] is False
        source.incoming.put_nowait(None)
        source.incoming.put_nowait(candle(replay_start, "ETHUSDT", 2))
        failure = json.loads(await stream.recv())
        assert failure["type"] == "feed_error"
        assert failure["details"] == {"symbol": "ETHUSDT"}
        source.incoming.put_nowait(candle(replay_start, "ETHUSDT", 2))
        await source.eth_recovery.wait()

        source_close_at = datetime.now(UTC)
        source_close = monotonic()
        source.incoming.put_nowait(candle(replay_start, "BTCUSDT", 4))
        source.incoming.put_nowait(candle(replay_start, "BTCUSDT", 4))
        source.incoming.put_nowait(candle(replay_start, "BTCUSDT", 5, final=False))
        btc = []
        final_received_at = None
        final_latency = None
        final_open_time = (replay_start + timedelta(minutes=4)).isoformat()
        for _ in range(10):
            item = json.loads(await stream.recv())["candle"]
            btc.append(item)
            if (
                item["timeframe"] == "1m"
                and item["open_time"] == final_open_time
                and item["is_final"]
            ):
                final_received_at = datetime.now(UTC)
                final_latency = monotonic() - source_close
        assert final_received_at is not None
        assert final_latency is not None and final_latency < 5
        record_property("recorded_source_close_utc", source_close_at.isoformat())
        record_property("final_candle_client_receipt_utc", final_received_at.isoformat())
        record_property("final_candle_client_latency_seconds", f"{final_latency:.6f}")
        assert [(row["timeframe"], row["is_final"]) for row in btc[6:10]] == [
            ("1m", True),
            ("5m", True),
            ("1m", False),
            ("5m", False),
        ]
        assert btc[7]["volume"] is None
        assert [
            datetime.fromisoformat(row["open_time"]) for row in btc if row["timeframe"] == "1m"
        ] == [replay_start + timedelta(minutes=i) for i in range(1, 6)]

        source.eth_release.set()
        assert [json.loads(await stream.recv())["candle"]["symbol"] for _ in range(2)] == [
            "ETHUSDT",
            "ETHUSDT",
        ]
        assert source.connections == 2

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repo = CandleRepository(connection)
        assert repo.history("BTCUSDT", "1m", replay_start, replay_start + timedelta(minutes=4)) == [
            candle(replay_start, "BTCUSDT", i) for i in range(5)
        ]
        assert len(repo.history("BTCUSDT", "5m", replay_start, replay_start)) == 1
