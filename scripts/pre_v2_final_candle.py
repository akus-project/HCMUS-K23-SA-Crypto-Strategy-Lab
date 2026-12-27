"""Measure recorded final close to packaged WebSocket receipt, without Binance."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic

import httpx
from psycopg import connect as pg_connect
from websockets.asyncio.client import ClientConnection
from websockets.asyncio.client import connect as ws_connect

from lab.market.persistence import CandleRepository
from scripts.pre_v2_baseline import START, history

FEED = Path("/benchmark/feed/candles.jsonl")


async def trial(
    client: httpx.AsyncClient,
    stream: ClientConnection,
    index: int,
    active: bool,
) -> dict[str, object]:
    candle = history(index + 1)[-1]
    body = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": START.isoformat(),
        "end": (START + timedelta(minutes=119)).isoformat(),
        "strategy_type": "moving_average",
        "parameters": {"fast_window": 3, "slow_window": 12},
        "initial_equity": 10_000,
        "fees_bps": 2,
        "slippage_bps": 1,
        "persist": False,
    }

    async def backtests() -> list[float]:
        durations = []
        for _ in range(40):
            begin = monotonic()
            response = await client.post("/api/experiments", json=body)
            response.raise_for_status()
            durations.append(monotonic() - begin)
        return durations

    task = asyncio.create_task(backtests()) if active else None
    if task is not None:
        await asyncio.sleep(0.03)
    payload = {
        "symbol": candle.symbol,
        "timeframe": candle.timeframe,
        "open_time": candle.open_time.isoformat(),
        "open": str(candle.open),
        "high": str(candle.high),
        "low": str(candle.low),
        "close": str(candle.close),
    }
    close_at = datetime.now(UTC)
    close_monotonic = monotonic()
    with FEED.open("a", encoding="utf-8") as destination:
        destination.write(json.dumps(payload, sort_keys=True) + "\n")
        destination.flush()
    received_at = None
    async with asyncio.timeout(8):
        while True:
            message = json.loads(await stream.recv())
            value = message.get("candle", {})
            if value.get("open_time") == candle.open_time.isoformat() and value.get("is_final"):
                received_at = datetime.now(UTC)
                break
    duration = monotonic() - close_monotonic
    overlapped = task is not None and not task.done()
    durations = await task if task is not None else []
    return {
        "close_at_utc": close_at.isoformat(),
        "received_at_utc": received_at.isoformat(),
        "close_to_client_seconds": duration,
        "backtest_request_count": len(durations),
        "backtest_overlapped_receipt": overlapped,
        "candle_open_time": candle.open_time.isoformat(),
        "fixture": "recorded file; includes 20ms polling, database commit and WebSocket transit",
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    candles = history(120)
    with pg_connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        last = repository.last_closed_minute("BTCUSDT")
        if last is None:
            for candle in candles:
                repository.upsert(candle)
        elif last != candles[-1].open_time:
            raise ValueError("benchmark needs only the 120-candle seeded range")
    FEED.touch(exist_ok=True)
    scenario_results: dict[str, list[dict[str, object]]] = {}
    results: dict[str, object] = {"scenarios": scenario_results}
    async with (
        httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=10) as client,
        ws_connect("ws://api:8000/ws") as stream,
    ):
        await stream.send(
            json.dumps(
                {
                    "action": "subscribe",
                    "topic": "candle",
                    "symbol": "BTCUSDT",
                    "timeframe": "1m",
                }
            )
        )
        response = json.loads(await stream.recv())
        assert response["type"] == "subscribed"
        for mode, active in (("idle", False), ("standalone", True)):
            samples = []
            for _ in range(3):
                index = 120 + sum(len(previous) for previous in scenario_results.values())
                samples.append(await trial(client, stream, index, active))
                scenario_results[mode] = samples
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
