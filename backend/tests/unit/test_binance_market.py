from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from websockets.asyncio.server import ServerConnection, serve

from lab.market.binance import BinanceMarketSource
from lab.market.models import Candle

START = datetime(2026, 1, 1, tzinfo=UTC)
MILLIS = int(START.timestamp() * 1000)


@pytest.mark.asyncio
async def test_binance_stream_normalizes_one_minute_candles_and_skips_bad_events() -> None:
    async def send_kline(socket: ServerConnection) -> None:
        assert socket.request is not None
        assert socket.request.path == "/stream?streams=btcusdt@kline_1m/ethusdt@kline_1m"
        await socket.send('{"stream":"ethusdt@kline_1m","data":{"k":{"x":"invalid"}}}')
        await socket.send(
            '{"stream":"btcusdt@kline_1m","data":{"k":'
            f'{{"s":"BTCUSDT","i":"1m","t":{MILLIS},'
            '"o":"10.50","h":"12","l":"9","c":"11","x":false}}}'
        )

    async with serve(send_kline, "127.0.0.1", 0) as server, httpx.AsyncClient() as client:
        port = server.sockets[0].getsockname()[1]
        source = BinanceMarketSource(client, stream_url=f"ws://127.0.0.1:{port}/stream?streams=")
        events = [event async for event in source.stream()]

    assert events == [
        Candle(
            "BTCUSDT",
            "1m",
            START,
            Decimal("10.50"),
            Decimal(12),
            Decimal(9),
            Decimal(11),
            None,
            False,
        )
    ]


@pytest.mark.asyncio
async def test_binance_backfill_requests_an_inclusive_closed_range() -> None:
    def fetch(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v3/klines"
        assert dict(request.url.params) == {
            "symbol": "ETHUSDT",
            "interval": "1m",
            "startTime": str(MILLIS),
            "endTime": str(MILLIS + 60_000),
            "limit": "2",
        }
        return httpx.Response(
            200,
            json=[
                [MILLIS, "10", "12", "9", "11", "3"],
                [MILLIS + 60_000, "11", "13", "10", "12", None],
            ],
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        candles = await BinanceMarketSource(client).history(
            "ETHUSDT", START, START + timedelta(minutes=1)
        )

    assert [candle.open_time for candle in candles] == [START, START + timedelta(minutes=1)]
    assert [candle.volume for candle in candles] == [Decimal(3), None]
    assert all(candle.symbol == "ETHUSDT" and candle.is_final for candle in candles)


@pytest.mark.asyncio
async def test_history_exposes_a_provider_independent_error() -> None:
    transport = httpx.MockTransport(lambda _request: httpx.Response(503))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(ConnectionError, match="candle history unavailable"):
            await BinanceMarketSource(client).history("ETHUSDT", START, START)
