"""Bounded WebSocket subscriptions for market data and leaderboard updates."""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from json import JSONDecodeError

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder

from lab.market.models import Candle
from lab.market.scope import SUPPORTED_SYMBOLS, SUPPORTED_TIMEFRAMES, validate_market_request

LeaderboardContext = tuple[str, str, datetime, datetime]
MAX_WS_CONNECTIONS_PER_OWNER = 4
MAX_GLOBAL_WS_CONNECTIONS = 64


@dataclass(eq=False)
class _Subscriber:
    owner_id: str | None = None
    topics: set[tuple[str, str]] = field(default_factory=set)
    leaderboard: LeaderboardContext | None = None
    events: asyncio.Queue[dict[str, object] | None] = field(
        default_factory=lambda: asyncio.Queue(maxsize=16)
    )
    saturated: bool = False

    def offer(self, event: dict[str, object], *, required: bool = True) -> None:
        if self.saturated:
            return
        if not self.events.full():
            self.events.put_nowait(event)
        elif required:
            self.saturated = True
            while not self.events.empty():
                self.events.get_nowait()
            self.events.put_nowait(None)


class MarketHub:
    def __init__(self) -> None:
        self._subscribers: set[_Subscriber] = set()

    def publish(self, candle: Candle) -> None:
        context = (candle.symbol, candle.timeframe)
        event = {"type": "candle", "candle": jsonable_encoder(asdict(candle))}
        for subscriber in self._subscribers:
            if context in subscriber.topics:
                subscriber.offer(event, required=candle.is_final)

    def publish_leaderboard(self, data: dict[str, object]) -> None:
        context = _leaderboard_context(data)
        owner_id = data.get("owner_id")
        if context is None or not isinstance(owner_id, str) or not owner_id:
            return
        for subscriber in self._subscribers:
            if subscriber.owner_id == owner_id and subscriber.leaderboard == context:
                subscriber.offer({"type": "leaderboard_updated"})

    def resync_leaderboards(self, owner_id: str | None = None) -> None:
        for subscriber in self._subscribers:
            if subscriber.leaderboard is None or subscriber.owner_id is None:
                continue
            if owner_id is not None and subscriber.owner_id != owner_id:
                continue
            subscriber.offer({"type": "leaderboard_updated"})

    def report_failure(self, symbol: str) -> None:
        for subscriber in self._subscribers:
            if any(topic_symbol == symbol for topic_symbol, _ in subscriber.topics):
                subscriber.offer(
                    {
                        "type": "feed_error",
                        "code": "market_update_failed",
                        "message": "Unable to update market data",
                        "details": {"symbol": symbol},
                    }
                )

    async def serve(
        self,
        socket: WebSocket,
        *,
        owner_id: str | None = None,
        subprotocol: str | None = None,
    ) -> None:
        if len(self._subscribers) >= MAX_GLOBAL_WS_CONNECTIONS:
            await socket.close(code=1013, reason="WebSocket capacity exhausted")
            return
        if owner_id is not None and (
            sum(1 for sub in self._subscribers if sub.owner_id == owner_id)
            >= MAX_WS_CONNECTIONS_PER_OWNER
        ):
            await socket.close(code=1013, reason="Owner WebSocket connection limit reached")
            return
        await socket.accept(subprotocol=subprotocol)
        subscriber = _Subscriber(owner_id=owner_id)
        self._subscribers.add(subscriber)
        reader = asyncio.create_task(_read_subscriptions(socket, subscriber))
        writer = asyncio.create_task(_write_events(socket, subscriber))
        try:
            done, _ = await asyncio.wait({reader, writer}, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except WebSocketDisconnect:
            pass
        finally:
            self._subscribers.discard(subscriber)
            reader.cancel()
            writer.cancel()
            await asyncio.gather(reader, writer, return_exceptions=True)


def _leaderboard_context(data: dict[str, object]) -> LeaderboardContext | None:
    symbol, timeframe = data.get("symbol"), data.get("timeframe")
    start, end = data.get("start"), data.get("end")
    if not (
        isinstance(symbol, str)
        and isinstance(timeframe, str)
        and isinstance(start, str)
        and isinstance(end, str)
    ):
        return None
    try:
        first, last = datetime.fromisoformat(start), datetime.fromisoformat(end)
        validate_market_request(symbol, timeframe, first, last)
        return symbol, timeframe, first.astimezone(UTC), last.astimezone(UTC)
    except (ValueError, OverflowError):
        return None


async def _read_subscriptions(socket: WebSocket, subscriber: _Subscriber) -> None:
    while True:
        try:
            message = await socket.receive_json()
        except (JSONDecodeError, TypeError):
            message = None
        if isinstance(message, dict) and message.get("topic") == "candle":
            action = message.get("action")
            symbol = message.get("symbol")
            timeframe = message.get("timeframe")
            if (
                isinstance(symbol, str)
                and symbol in SUPPORTED_SYMBOLS
                and isinstance(timeframe, str)
                and timeframe in SUPPORTED_TIMEFRAMES
                and action in ("subscribe", "unsubscribe")
            ):
                if action == "subscribe":
                    subscriber.topics.add((symbol, timeframe))
                else:
                    subscriber.topics.discard((symbol, timeframe))
                subscriber.offer(
                    {
                        "type": f"{action}d",
                        "topic": "candle",
                        "symbol": symbol,
                        "timeframe": timeframe,
                    }
                )
                continue
        if isinstance(message, dict) and message.get("topic") == "leaderboard":
            context = _leaderboard_context(message)
            action = message.get("action")
            requested_owner = message.get("owner_id")
            if subscriber.owner_id is None or (
                requested_owner is not None and requested_owner != subscriber.owner_id
            ):
                subscriber.offer(
                    {
                        "type": "error",
                        "code": "forbidden",
                        "message": "Leaderboard subscription is not authorized for this owner",
                        "details": {},
                    }
                )
                continue
            if context is not None and action in ("subscribe", "unsubscribe"):
                if action == "subscribe":
                    subscriber.leaderboard = context
                elif context == subscriber.leaderboard:
                    subscriber.leaderboard = None
                subscriber.offer({"type": f"{action}d", "topic": "leaderboard"})
                continue
        subscriber.offer(
            {
                "type": "error",
                "code": "invalid_subscription",
                "message": "Expected a supported candle or leaderboard subscription",
                "details": {},
            }
        )


async def _write_events(socket: WebSocket, subscriber: _Subscriber) -> None:
    try:
        while (event := await subscriber.events.get()) is not None:
            async with asyncio.timeout(5):
                await socket.send_json(event)
    except TimeoutError:
        pass
    await socket.close(code=1013, reason="Refetch market history and reconnect")
