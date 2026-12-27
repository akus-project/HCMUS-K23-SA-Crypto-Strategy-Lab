"""Sample packaged API reads during idle and standalone fixture backtests."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time
from pathlib import Path
from typing import cast
from urllib.parse import urlencode

import httpx
from pre_v2_baseline import history, percentile


async def probe(client: httpx.AsyncClient, path: str, samples: list[float]) -> None:
    start = time.perf_counter()
    response = await client.get(path)
    samples.append(time.perf_counter() - start)
    response.raise_for_status()


async def scenario(client: httpx.AsyncClient, active: bool) -> dict[str, object]:
    candles = history(120)
    window = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": candles[0].open_time.isoformat(),
        "end": candles[-1].open_time.isoformat(),
    }
    chart = "/api/candles?" + urlencode(window)
    rank = "/api/leaderboard?" + urlencode(window)
    body = {
        **window,
        "strategy_type": "moving_average",
        "parameters": {"fast_window": 3, "slow_window": 12},
        "initial_equity": 10_000,
        "fees_bps": 2,
        "slippage_bps": 1,
        "persist": False,
    }
    chart_samples: list[float] = []
    rank_samples: list[float] = []
    backtest_samples: list[float] = []

    async def backtests() -> None:
        for _ in range(40):
            start = time.perf_counter()
            response = await client.post("/api/experiments", json=body)
            backtest_samples.append(time.perf_counter() - start)
            response.raise_for_status()

    job = asyncio.create_task(backtests()) if active else None
    for _ in range(40):
        await asyncio.gather(
            probe(client, chart, chart_samples),
            probe(client, rank, rank_samples),
        )
        if not active:
            await asyncio.sleep(0.005)
    if job is not None:
        await job
    return {
        "chart_seconds": chart_samples,
        "chart_p95_seconds": percentile(chart_samples, 0.95),
        "rank_seconds": rank_samples,
        "rank_p95_seconds": percentile(rank_samples, 0.95),
        "backtest_seconds": backtest_samples,
        "backtest_p95_seconds": (percentile(backtest_samples, 0.95) if backtest_samples else None),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    trials_by_mode: dict[str, list[dict[str, object]]] = {}
    result: dict[str, object] = {
        "fixture": "120 synthetic 1m candles, 40 chart and rank reads per trial",
        "standalone_backtests_per_active_trial": 40,
        "trials": trials_by_mode,
    }
    async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=15) as client:
        for name, active in (("idle", False), ("standalone", True)):
            trials = [await scenario(client, active) for _ in range(3)]
            trials_by_mode[name] = trials
            result[f"{name}_median_chart_p95_seconds"] = statistics.median(
                cast(float, trial["chart_p95_seconds"]) for trial in trials
            )
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
