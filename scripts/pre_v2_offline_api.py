"""Package-time API entrypoint with a silent recorded-source fixture."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import uvicorn

import lab.api
from lab.market.models import Candle


class IdleRecordedSource:
    path = Path("/benchmark/feed/candles.jsonl")

    async def stream(self) -> AsyncIterator[Candle]:
        offset = 0
        while True:
            if self.path.exists():
                with self.path.open(encoding="utf-8") as source:
                    source.seek(offset)
                    while line := source.readline():
                        value = json.loads(line)
                        yield Candle(
                            value["symbol"],
                            value["timeframe"],
                            datetime.fromisoformat(value["open_time"]),
                            Decimal(str(value["open"])),
                            Decimal(str(value["high"])),
                            Decimal(str(value["low"])),
                            Decimal(str(value["close"])),
                            None,
                            True,
                        )
                    offset = source.tell()
            await asyncio.sleep(0.02)

    async def history(self, symbol: str, start: datetime, end: datetime) -> list[Candle]:
        return []


vars(lab.api)["BinanceMarketSource"] = lambda _client: IdleRecordedSource()
uvicorn.run(lab.api.app, host="0.0.0.0", port=8000)
