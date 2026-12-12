import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import WebSocket

from lab.market.models import Candle
from lab.platform.market_websocket import MarketHub


def bar(symbol: str, *, final: bool = True) -> Candle:
    return Candle(
        symbol,
        "1m",
        datetime(2026, 1, 1, tzinfo=UTC),
        Decimal(10),
        Decimal(12),
        Decimal(9),
        Decimal(11),
        None,
        final,
    )


class Connection:
    def __init__(self) -> None:
        self.inbox = asyncio.Queue[dict[str, object]]()
        self.outbox = asyncio.Queue[dict[str, object]]()
        self.inbox.put_nowait({"type": "websocket.connect"})
        self.socket = WebSocket(
            {"type": "websocket"},
            receive=self.inbox.get,
            send=self.outbox.put,
        )

    async def command(self, action: str, symbol: str) -> str:
        message = {"action": action, "symbol": symbol, "topic": "candle", "timeframe": "1m"}
        self.inbox.put_nowait({"type": "websocket.receive", "text": json.dumps(message)})
        return json.loads((await self.outbox.get())["text"])["type"]

    async def disconnect(self) -> None:
        await self.inbox.put({"type": "websocket.disconnect", "code": 1000})


@pytest.mark.asyncio
async def test_unsubscribe_keeps_other_context_subscribed() -> None:
    hub = MarketHub()
    client = Connection()
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        tasks.create_task(hub.serve(client.socket))
        assert (await client.outbox.get())["type"] == "websocket.accept"
        assert await client.command("subscribe", "BTCUSDT") == "subscribed"
        assert await client.command("subscribe", "ETHUSDT") == "subscribed"
        assert await client.command("unsubscribe", "ETHUSDT") == "unsubscribed"
        hub.publish(bar("ETHUSDT"))
        hub.publish(bar("BTCUSDT"))
        assert json.loads((await client.outbox.get())["text"])["candle"]["symbol"] == "BTCUSDT"
        await client.disconnect()


@pytest.mark.asyncio
async def test_subscriber_with_full_buffer_disconnects_for_history_recovery() -> None:
    hub = MarketHub()
    client = Connection()
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        tasks.create_task(hub.serve(client.socket))
        assert (await client.outbox.get())["type"] == "websocket.accept"
        assert await client.command("subscribe", "BTCUSDT") == "subscribed"
        for _ in range(16):
            hub.publish(bar("BTCUSDT", final=False))
        hub.publish(bar("BTCUSDT"))
        close = await client.outbox.get()
        assert close["type"] == "websocket.close"
        assert close["code"] == 1013


@pytest.mark.asyncio
async def test_leaderboard_updates_only_reach_the_matching_context() -> None:
    hub = MarketHub()
    client = Connection()
    message = {
        "action": "subscribe",
        "topic": "leaderboard",
        "symbol": "BTCUSDT",
        "timeframe": "5m",
        "start": "2026-01-01T00:00:00.000Z",
        "end": "2026-01-01T23:55:00.000Z",
    }
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        tasks.create_task(hub.serve(client.socket))
        assert (await client.outbox.get())["type"] == "websocket.accept"
        await client.inbox.put({"type": "websocket.receive", "text": json.dumps(message)})
        assert json.loads((await client.outbox.get())["text"]) == {
            "type": "subscribed",
            "topic": "leaderboard",
        }
        hub.publish_leaderboard({**message, "symbol": "ETHUSDT"})
        hub.publish_leaderboard({**message, "end": "2026-01-01T23:50:00+00:00"})
        hub.publish_leaderboard({**message, "end": "2026-01-01T23:55:00+00:00"})
        assert json.loads((await client.outbox.get())["text"]) == {
            "type": "leaderboard_updated",
        }
        assert client.outbox.empty()
        await client.disconnect()
