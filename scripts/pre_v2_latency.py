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

from lab.market.models import Candle
from scripts.pre_v2_baseline import historical_history, history, percentile


def request_window(candles: list[Candle]) -> dict[str, str]:
    return {
        "symbol": candles[0].symbol,
        "timeframe": candles[0].timeframe,
        "start": candles[0].open_time.isoformat(),
        "end": candles[-1].open_time.isoformat(),
    }


async def probe(
    client: httpx.AsyncClient,
    path: str,
    samples: list[float],
    failures: list[dict[str, object]],
) -> None:
    start = time.perf_counter()
    try:
        response = await client.get(path)
    except httpx.RequestError as error:
        failures.append({"route": path.split("?", 1)[0], "error": type(error).__name__})
    else:
        if not response.is_success:
            failures.append({"route": path.split("?", 1)[0], "status": response.status_code})
    finally:
        samples.append(time.perf_counter() - start)


async def scenario(
    client: httpx.AsyncClient, active: bool, candles: list[Candle]
) -> dict[str, object]:
    window = request_window(candles)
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
    failures: list[dict[str, object]] = []

    async def backtests() -> None:
        for _ in range(40):
            start = time.perf_counter()
            try:
                response = await client.post("/api/experiments", json=body)
            except httpx.RequestError as error:
                failures.append({"route": "/api/experiments", "error": type(error).__name__})
            else:
                if not response.is_success:
                    failures.append({"route": "/api/experiments", "status": response.status_code})
            finally:
                backtest_samples.append(time.perf_counter() - start)

    job = asyncio.create_task(backtests()) if active else None
    for _ in range(40):
        await asyncio.gather(
            probe(client, chart, chart_samples, failures),
            probe(client, rank, rank_samples, failures),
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
        "request_failures": failures,
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--archive-dir", type=Path)
    parser.add_argument("--candle-count", type=int, default=120)
    args = parser.parse_args()
    if args.candle_count < 1 or (args.archive_dir is None and args.candle_count != 120):
        parser.error("candle count requires a historical archive")
    candles = (
        historical_history(args.archive_dir, args.candle_count)
        if args.archive_dir is not None
        else history(120)
    )
    trials_by_mode: dict[str, list[dict[str, object]]] = {}
    result: dict[str, object] = {
        "source": (
            "pinned Binance Vision BTCUSDT 5m final prefix"
            if args.archive_dir is not None
            else "120 synthetic 1m candles"
        ),
        "candles": len(candles),
        "dataset_range": request_window(candles),
        "standalone_backtests_per_active_trial": 40,
        "trials": trials_by_mode,
    }
    async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=15) as client:
        for name, active in (("idle", False), ("standalone", True)):
            trials: list[dict[str, object]] = []
            trials_by_mode[name] = trials
            for _ in range(3):
                trial = await scenario(client, active, candles)
                trials.append(trial)
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(result, indent=2) + "\n")
            result[f"{name}_median_chart_p95_seconds"] = statistics.median(
                cast(float, trial["chart_p95_seconds"]) for trial in trials
            )
            result[f"{name}_status"] = (
                "complete"
                if all(not trial["request_failures"] for trial in trials)
                else "incomplete"
            )
            args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
