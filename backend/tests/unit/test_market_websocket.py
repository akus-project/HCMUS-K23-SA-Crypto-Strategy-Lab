import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import WebSocket

from lab.market.models import Candle
from lab.platform.market_websocket import MarketHub
from lab.platform.ws_tickets import extract_protocol_ticket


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
        self.block_candle_sends = False
        self.candle_send_started = asyncio.Event()
        self.release_candle_send = asyncio.Event()
        self.release_candle_send.set()
        self.inbox.put_nowait({"type": "websocket.connect"})
        self.socket = WebSocket(
            {"type": "websocket"},
            receive=self.inbox.get,
            send=self._send,
        )

    async def _send(self, message: dict[str, object]) -> None:
        if self.block_candle_sends and message.get("type") == "websocket.send":
            self.candle_send_started.set()
            await self.release_candle_send.wait()
        await self.outbox.put(message)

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
async def test_slow_subscriber_is_disconnected_without_blocking_other_subscribers() -> None:
    hub = MarketHub()
    slow = Connection()
    healthy = Connection()
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        tasks.create_task(hub.serve(slow.socket))
        tasks.create_task(hub.serve(healthy.socket))
        assert (await slow.outbox.get())["type"] == "websocket.accept"
        assert (await healthy.outbox.get())["type"] == "websocket.accept"
        assert await slow.command("subscribe", "BTCUSDT") == "subscribed"
        assert await healthy.command("subscribe", "BTCUSDT") == "subscribed"

        slow.block_candle_sends = True
        slow.release_candle_send.clear()
        hub.publish(bar("BTCUSDT", final=False))
        await slow.candle_send_started.wait()
        assert json.loads((await healthy.outbox.get())["text"])["candle"]["is_final"] is False

        for _ in range(16):
            hub.publish(bar("BTCUSDT", final=False))
            await asyncio.sleep(0)
            assert json.loads((await healthy.outbox.get())["text"])["candle"]["is_final"] is False

        hub.publish(bar("BTCUSDT"))
        await asyncio.sleep(0)
        final = json.loads((await healthy.outbox.get())["text"])["candle"]
        assert final["is_final"] is True

        slow.release_candle_send.set()
        await slow.outbox.get()
        close = await slow.outbox.get()
        assert close["type"] == "websocket.close"
        assert close["code"] == 1013
        await slow.disconnect()
        await healthy.disconnect()


@pytest.mark.asyncio
async def test_leaderboard_updates_only_reach_the_matching_context_and_owner() -> None:
    hub = MarketHub()
    alice = Connection()
    bob = Connection()
    message = {
        "action": "subscribe",
        "topic": "leaderboard",
        "symbol": "BTCUSDT",
        "timeframe": "5m",
        "start": "2026-01-01T00:00:00.000Z",
        "end": "2026-01-01T23:55:00.000Z",
    }
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        tasks.create_task(hub.serve(alice.socket, owner_id="oidc:alice"))
        tasks.create_task(hub.serve(bob.socket, owner_id="oidc:bob"))
        assert (await alice.outbox.get())["type"] == "websocket.accept"
        assert (await bob.outbox.get())["type"] == "websocket.accept"
        await alice.inbox.put({"type": "websocket.receive", "text": json.dumps(message)})
        await bob.inbox.put({"type": "websocket.receive", "text": json.dumps(message)})
        assert json.loads((await alice.outbox.get())["text"]) == {
            "type": "subscribed",
            "topic": "leaderboard",
        }
        assert json.loads((await bob.outbox.get())["text"]) == {
            "type": "subscribed",
            "topic": "leaderboard",
        }
        hub.publish_leaderboard({**message, "owner_id": "oidc:alice", "symbol": "ETHUSDT"})
        hub.publish_leaderboard(
            {**message, "owner_id": "oidc:alice", "end": "2026-01-01T23:50:00+00:00"}
        )
        hub.publish_leaderboard(
            {**message, "owner_id": "oidc:alice", "end": "2026-01-01T23:55:00+00:00"}
        )
        assert json.loads((await alice.outbox.get())["text"]) == {
            "type": "leaderboard_updated",
        }
        assert alice.outbox.empty()
        assert bob.outbox.empty()
        await alice.disconnect()
        await bob.disconnect()


@pytest.mark.asyncio
async def test_foreign_or_unauthenticated_leaderboard_subscription_is_denied() -> None:
    hub = MarketHub()
    anonymous = Connection()
    alice = Connection()
    sub = {
        "action": "subscribe",
        "topic": "leaderboard",
        "symbol": "BTCUSDT",
        "timeframe": "5m",
        "start": "2026-01-01T00:00:00.000Z",
        "end": "2026-01-01T23:55:00.000Z",
    }
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        tasks.create_task(hub.serve(anonymous.socket))
        tasks.create_task(hub.serve(alice.socket, owner_id="oidc:alice"))
        assert (await anonymous.outbox.get())["type"] == "websocket.accept"
        assert (await alice.outbox.get())["type"] == "websocket.accept"

        await anonymous.inbox.put({"type": "websocket.receive", "text": json.dumps(sub)})
        assert json.loads((await anonymous.outbox.get())["text"])["code"] == "forbidden"

        await alice.inbox.put(
            {"type": "websocket.receive", "text": json.dumps({**sub, "owner_id": "oidc:bob"})}
        )
        assert json.loads((await alice.outbox.get())["text"])["code"] == "forbidden"

        await anonymous.disconnect()
        await alice.disconnect()


@pytest.mark.asyncio
async def test_shared_candles_contain_no_private_data() -> None:
    hub = MarketHub()
    alice = Connection()
    bob = Connection()
    async with asyncio.timeout(2), asyncio.TaskGroup() as tasks:
        tasks.create_task(hub.serve(alice.socket, owner_id="oidc:alice"))
        tasks.create_task(hub.serve(bob.socket, owner_id="oidc:bob"))
        assert (await alice.outbox.get())["type"] == "websocket.accept"
        assert (await bob.outbox.get())["type"] == "websocket.accept"
        assert await alice.command("subscribe", "BTCUSDT") == "subscribed"
        assert await bob.command("subscribe", "BTCUSDT") == "subscribed"

        hub.publish(bar("BTCUSDT"))
        alice_event = json.loads((await alice.outbox.get())["text"])
        bob_event = json.loads((await bob.outbox.get())["text"])
        assert alice_event == bob_event
        assert set(alice_event.keys()) == {"type", "candle"}
        assert "owner_id" not in json.dumps(alice_event)
        assert "ticket" not in json.dumps(alice_event)
        await alice.disconnect()
        await bob.disconnect()


def test_extract_protocol_ticket_parses_subprotocols() -> None:
    assert extract_protocol_ticket("lab-v1, ticket.secret-123") == ("secret-123", "lab-v1")
    assert extract_protocol_ticket("ticket.only-token") == ("only-token", "ticket.only-token")
    assert extract_protocol_ticket("lab-v1") == (None, "lab-v1")
    assert extract_protocol_ticket(None) == (None, None)
