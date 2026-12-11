"""Bounded WebSocket subscriptions for live market data."""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
from json import JSONDecodeError

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder

from lab.market.models import Candle
from lab.market.scope import SUPPORTED_SYMBOLS, SUPPORTED_TIMEFRAMES


@dataclass(eq=False)
class _Subscriber:
    topics: set[tuple[str, str]] = field(default_factory=set)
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

    async def serve(self, socket: WebSocket) -> None:
        await socket.accept()
        subscriber = _Subscriber()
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
        subscriber.offer(
            {
                "type": "error",
                "code": "invalid_subscription",
                "message": "Expected a candle action and a supported symbol and timeframe",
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
