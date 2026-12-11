"""Binance Spot transport and normalization for one-minute candles."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

import httpx
from pydantic import BaseModel, Field, StrictBool, StrictInt
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from lab.market.models import Candle
from lab.market.scope import SUPPORTED_SYMBOLS

_STREAM_URL = "wss://stream.binance.com:9443/stream?streams="
_HISTORY_URL = "https://api.binance.com/api/v3/klines"
logger = logging.getLogger(__name__)


class _Kline(BaseModel):
    symbol: str = Field(alias="s")
    interval: Literal["1m"] = Field(alias="i")
    open_ms: StrictInt = Field(alias="t")
    open: Decimal = Field(alias="o")
    high: Decimal = Field(alias="h")
    low: Decimal = Field(alias="l")
    close: Decimal = Field(alias="c")
    volume: Decimal | None = Field(default=None, alias="v")
    final: StrictBool = Field(alias="x")


class _Data(BaseModel):
    k: _Kline


class _Message(BaseModel):
    stream: str
    data: _Data


class BinanceMarketSource:
    def __init__(self, client: httpx.AsyncClient, *, stream_url: str = _STREAM_URL) -> None:
        self._client = client
        self._stream_url = stream_url

    async def stream(self) -> AsyncIterator[Candle]:
        streams = "/".join(f"{symbol.lower()}@kline_1m" for symbol in sorted(SUPPORTED_SYMBOLS))
        try:
            async with connect(self._stream_url + streams, max_size=4096) as socket:
                messages = aiter(socket)
                while True:
                    try:
                        async with asyncio.timeout(15):
                            raw = await anext(messages)
                    except StopAsyncIteration:
                        return
                    try:
                        message = _Message.model_validate_json(raw)
                        item = message.data.k
                        if message.stream != f"{item.symbol.lower()}@kline_1m":
                            raise ValueError("kline stream and symbol do not match")
                        candle = _candle(
                            item.symbol,
                            item.open_ms,
                            item.open,
                            item.high,
                            item.low,
                            item.close,
                            item.volume,
                            item.final,
                        )
                    except (ValueError, OverflowError):
                        logger.warning("binance_kline_rejected")
                        continue
                    yield candle
        except WebSocketException as error:
            raise ConnectionError("Binance WebSocket unavailable") from error

    async def history(self, symbol: str, start: datetime, end: datetime) -> list[Candle]:
        try:
            response = await self._client.get(
                _HISTORY_URL,
                params={
                    "symbol": symbol,
                    "interval": "1m",
                    "startTime": int(start.timestamp() * 1000),
                    "endTime": int(end.timestamp() * 1000),
                    "limit": int((end - start).total_seconds() // 60) + 1,
                },
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise ConnectionError("Binance candle history unavailable") from error
        rows = response.json()
        if not isinstance(rows, list):
            raise ValueError("invalid Binance history response")
        candles = []
        for row in rows:
            if not isinstance(row, list) or len(row) < 6 or type(row[0]) is not int:
                raise ValueError("invalid Binance history kline")
            try:
                candles.append(
                    _candle(
                        symbol,
                        row[0],
                        Decimal(row[1]),
                        Decimal(row[2]),
                        Decimal(row[3]),
                        Decimal(row[4]),
                        Decimal(row[5]) if row[5] is not None else None,
                        True,
                    )
                )
            except (InvalidOperation, TypeError, OverflowError) as error:
                raise ValueError("invalid Binance history kline") from error
        return candles


def _candle(
    symbol: str,
    time_ms: int,
    open_price: Decimal,
    high: Decimal,
    low: Decimal,
    close: Decimal,
    volume: Decimal | None,
    final: bool,
) -> Candle:
    if symbol not in SUPPORTED_SYMBOLS or time_ms % 60_000:
        raise ValueError("invalid Binance candle identity")
    if (
        not all(price.is_finite() for price in (open_price, high, low, close))
        or not 0 < low <= min(open_price, close) <= max(open_price, close) <= high
        or (volume is not None and (not volume.is_finite() or volume < 0))
    ):
        raise ValueError("invalid Binance candle values")
    return Candle(
        symbol,
        "1m",
        datetime.fromtimestamp(time_ms // 1000, UTC),
        open_price,
        high,
        low,
        close,
        volume,
        final,
    )
