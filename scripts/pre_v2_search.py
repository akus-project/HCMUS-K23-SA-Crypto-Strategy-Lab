"""Measure real packaged search submissions on an isolated disposable stack."""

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
from uuid import UUID

import httpx
from psycopg import AsyncConnection, connect

from lab.backtest.experiments import dataset_hash
from lab.market.models import Candle
from lab.market.persistence import CandleRepository
from lab.search.queue import PostgresJobQueue
from lab.strategy.persistence import StrategyDefinitionRepository
from scripts.pre_v2_baseline import SEED, definitions, historical_history, history, percentile
from scripts.pre_v2_followup import ACTIVE_WAIT_SQL, validate_trials, wait_occupancy_seconds


def search_request(
    candles: list[Candle], versions: list[dict[str, object]], count: int
) -> dict[str, object]:
    return {
        "strategy_versions": versions,
        "symbol": candles[0].symbol,
        "timeframe": candles[0].timeframe,
        "start": candles[0].open_time.isoformat(),
        "end": candles[-1].open_time.isoformat(),
        "seed": SEED,
        "initial_equity": 10_000,
        "fees_bps": 2,
        "slippage_bps": 1,
        "max_candidates": count,
    }


async def prepare(count: int, candles: list[Candle]) -> tuple[list[dict[str, object]], str]:
    versions = 3 if count <= 100 else 5
    items = definitions(versions)
    with connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        for candle in candles:
            repository.upsert(candle)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        store = StrategyDefinitionRepository(connection)
        for item in items:
            try:
                saved = await store.get(item.strategy_id, item.version)
            except ValueError:
                await store.add(item)
            else:
                if saved != item:
                    raise ValueError("benchmark strategy version differs from pinned definition")
    return (
        [{"strategy_id": str(item.strategy_id), "version": item.version} for item in items],
        dataset_hash(candles),
    )


async def timed_get(
    client: httpx.AsyncClient,
    path: str,
    samples: list[float],
    errors: list[dict[str, object]],
) -> None:
    start = time.perf_counter()
    try:
        response = await client.get(path)
    except httpx.RequestError as error:
        errors.append({"route": path.split("?", 1)[0], "error": type(error).__name__})
    else:
        if not response.is_success:
            errors.append({"route": path.split("?", 1)[0], "status": response.status_code})
    finally:
        samples.append(time.perf_counter() - start)


async def run_trial(
    client: httpx.AsyncClient,
    count: int,
    independent_runs: int,
    versions: list[dict[str, object]],
    expected_hash: str,
    deadline_seconds: float,
    candles: list[Candle],
) -> dict[str, object]:
    query = urlencode(
        {
            "symbol": candles[0].symbol,
            "timeframe": candles[0].timeframe,
            "start": candles[0].open_time.isoformat(),
            "end": candles[-1].open_time.isoformat(),
        }
    )
    chart_path = f"/api/candles?{query}"
    body = search_request(candles, versions, count)
    start = time.perf_counter()
    responses = await asyncio.gather(
        *(client.post("/api/search-runs", json=body) for _ in range(independent_runs))
    )
    for response in responses:
        response.raise_for_status()
    ids = [UUID(response.json()["id"]) for response in responses]
    read_samples: list[float] = []
    chart_samples: list[float] = []
    request_errors: list[dict[str, object]] = []
    ready_age: list[float] = []
    db_lock_wait: list[int] = []
    db_wait_samples: list[tuple[float, int]] = []
    run_states: list[dict[str, object]] = []
    while time.perf_counter() - start < deadline_seconds:
        await timed_get(
            client, "/api/leaderboard?" + chart_path.split("?", 1)[1], read_samples, request_errors
        )
        await timed_get(client, chart_path, chart_samples, request_errors)
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            queue = PostgresJobQueue(connection)
            run_states = [await queue.get_run(run_id) for run_id in ids]
            metrics = await queue.metrics()
            ready_age.append(max(metrics.oldest_ready_seconds.values(), default=0))
            cursor = await connection.execute(ACTIVE_WAIT_SQL)
            lock_row = await cursor.fetchone()
            assert lock_row is not None
            db_lock_wait.append(lock_row[0])
            db_wait_samples.append((time.perf_counter() - start, lock_row[1]))
        if all(state["state"] in ("completed", "failed") for state in run_states):
            break
        await asyncio.sleep(0.5)
    deadline_reached = not all(state["state"] in ("completed", "failed") for state in run_states)
    if deadline_reached:
        for run_id in ids:
            await client.post(f"/api/search-runs/{run_id}/pause")
        await asyncio.sleep(2)
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            queue = PostgresJobQueue(connection)
            run_states = [await queue.get_run(run_id) for run_id in ids]
    elapsed = time.perf_counter() - start
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        cursor = await connection.execute(
            """
            SELECT count(*), count(DISTINCT payload::jsonb #>> '{outcome,experiment_id}'),
                   count(*) FILTER (WHERE state = 'failed'),
                   count(*) FILTER (WHERE state = 'succeeded'),
                   count(*) FILTER (WHERE state IN ('queued','running'))
            FROM jobs WHERE run_id = ANY(%s) AND job_class = 'candidate_evaluation'
            """,
            (ids,),
        )
        counters = await cursor.fetchone()
        assert counters is not None
        requested, unique, failed, succeeded, remaining = counters
    return {
        "requested": count * independent_runs,
        "job_count": requested,
        "succeeded": succeeded,
        "failed": failed,
        "remaining": remaining,
        "unique_experiments": unique,
        "run_states": [
            {
                "state": state["state"],
                "tested": state["tested"],
                "failure_count": state["failure_count"],
                "stop_reason": state["stop_reason"],
            }
            for state in run_states
        ],
        "seconds": elapsed,
        "throughput_per_second": unique / elapsed,
        "chart_samples_seconds": chart_samples,
        "api_samples_seconds": read_samples,
        "request_errors": request_errors,
        "chart_p95_seconds": percentile(chart_samples, 0.95),
        "api_p95_seconds": percentile(read_samples, 0.95),
        "oldest_ready_seconds": ready_age,
        "database_lock_wait_samples": db_lock_wait,
        "database_any_wait_samples": db_wait_samples,
        "database_wait_backend_seconds_estimate": wait_occupancy_seconds(db_wait_samples),
        "dataset_sha256": expected_hash,
        "status": (
            "complete"
            if not deadline_reached
            and not request_errors
            and all(
                state["state"] == "completed" and state["tested"] == count for state in run_states
            )
            and unique == count * independent_runs
            and failed == remaining == 0
            else "incomplete"
        ),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", type=int, choices=(11, 100, 1000), required=True)
    parser.add_argument("--runs", type=int, choices=(1, 2), required=True)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--isolated-trial", action="store_true")
    parser.add_argument("--deadline-seconds", type=float, default=120)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive-dir", type=Path)
    parser.add_argument("--candle-count", type=int, default=120)
    args = parser.parse_args()
    try:
        validate_trials(args.trials, isolated=args.isolated_trial)
    except ValueError as error:
        parser.error(str(error))
    if args.deadline_seconds <= 0:
        parser.error("require a positive deadline")
    if args.candle_count < 1 or (args.archive_dir is None and args.candle_count != 120):
        parser.error("candle count requires a historical archive")
    candles = (
        historical_history(args.archive_dir, args.candle_count)
        if args.archive_dir is not None
        else history(120)
    )
    versions, hash_value = await prepare(args.candidates, candles)
    trials: list[dict[str, object]] = []
    result: dict[str, object] = {
        "source": (
            "pinned Binance Vision BTCUSDT 5m final prefix, packaged API and worker"
            if args.archive_dir is not None
            else "deterministic synthetic candle fixture, packaged API and worker"
        ),
        "first_open_utc": candles[0].open_time.isoformat(),
        "last_open_utc": candles[-1].open_time.isoformat(),
        "candle_count": len(candles),
        "candidates_per_run": args.candidates,
        "independent_runs": args.runs,
        "seed": SEED,
        "dataset_sha256": hash_value,
        "strategy_versions": versions,
        "trials": trials,
    }
    async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=10) as client:
        for _ in range(args.trials):
            trial = await run_trial(
                client,
                args.candidates,
                args.runs,
                versions,
                hash_value,
                args.deadline_seconds,
                candles,
            )
            trials.append(trial)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result, indent=2, default=str) + "\n")
            if trial["status"] != "complete":
                break
    completed = [trial for trial in trials if trial["status"] == "complete"]
    if completed:
        result["median_throughput"] = statistics.median(
            cast(float, trial["throughput_per_second"]) for trial in completed
        )
    args.out.write_text(json.dumps(result, indent=2, default=str) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
