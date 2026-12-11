from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from psycopg import AsyncConnection, connect

from lab.market.models import Candle
from lab.market.persistence import CandleRepository
from lab.search.models import SearchRequest, StrategyReference
from lab.search.persistence import SearchRepository
from lab.search.random import Candidate
from lab.strategy import StrategyDefinition
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.registry import create_default_registry


def request() -> SearchRequest:
    start = datetime(2026, 2, 11, tzinfo=UTC)
    return SearchRequest(
        symbol="BTCUSDT",
        timeframe="1m",
        start=start,
        end=start + timedelta(minutes=7),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        seed=11,
        strategies=[
            StrategyReference(strategy_definition_id=uuid4(), strategy_version=1),
            StrategyReference(strategy_definition_id=uuid4(), strategy_version=1),
        ],
        max_candidates=2,
    )


@asynccontextmanager
async def manual_dispatch() -> AsyncIterator[SearchRepository]:
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        # Keep the Compose worker from taking on claims controlled by this test.
        await connection.execute("SELECT pg_advisory_lock(hashtext('lab.search.jobs'))")
        yield SearchRepository(connection)


@pytest.mark.asyncio
async def test_paused_run_does_not_reclaim_expired_work_until_resume() -> None:
    spec = request()
    candidate = Candidate(tuple((ref.strategy_definition_id, 1) for ref in spec.strategies))
    async with manual_dispatch() as worker:
        run_id = await worker.create(spec, "test-dataset")
        preparation = await worker.claim(("search.run",), run_id=run_id)
        assert preparation is not None
        await worker.prepare(preparation, candidate)
        first = await worker.claim(("backtest.execute",), run_id=run_id)
        assert first is not None

        assert await worker.pause(run_id) == "pausing"
        assert await worker.claim(("search.run", "backtest.execute"), run_id=run_id) is None
        await worker.connection.execute(
            "UPDATE jobs SET lease_until = clock_timestamp() - interval '1 second' WHERE id = %s",
            (first.id,),
        )
        await worker.maintain()
        paused = await worker.read(run_id)
        assert paused["status"] == "paused"
        assert await worker.claim(("backtest.execute",), run_id=run_id) is None

    async with manual_dispatch() as restarted:
        assert (await restarted.read(run_id))["elapsed_seconds"] == paused["elapsed_seconds"]
        assert await restarted.resume(run_id) == "running"
        second = await restarted.claim(("backtest.execute",), run_id=run_id)
        assert second is not None and second.id == first.id and second.token != first.token

        async def stale_experiment() -> UUID:
            pytest.fail("Expired claims must never persist experiments")

        assert await restarted.record_success(first, 1, stale_experiment) is None
        assert not await restarted.record_failure(first, "late result")
        assert await restarted.record_failure(second, "candidate rejected")
        state = await restarted.read(run_id)
        assert (state["tested"], state["failed"], state["status"]) == (1, 1, "running")
        next_preparation = await restarted.claim(("search.run",), run_id=run_id)
        assert next_preparation is not None and next_preparation.ordinal == 1
        await restarted.prepare(next_preparation, None)
        assert (await restarted.read(run_id))["stop_reason"] == "space_exhausted"


@pytest.mark.asyncio
async def test_pause_drains_claim_and_resume_preserves_stop_progress() -> None:
    spec = request()
    spec.max_candidates = None
    spec.max_no_improvement = 2
    left, right = [(ref.strategy_definition_id, 1) for ref in spec.strategies]
    third = (uuid4(), 1)
    async with manual_dispatch() as worker:
        run_id = await worker.create(spec, "test-dataset")
        preparation = await worker.claim(("search.run",), run_id=run_id)
        assert preparation is not None and preparation.ordinal == 0
        await worker.prepare(preparation, Candidate((left, right)))
        first = await worker.claim(("backtest.execute",), run_id=run_id)
        assert first is not None
        assert await worker.pause(run_id) == "pausing"
        assert await worker.record_failure(first, "first candidate rejected")
        paused = await worker.read(run_id)
        assert (paused["status"], paused["tested"], paused["failed"]) == ("paused", 1, 1)
        assert await worker.claim(("search.run",), run_id=run_id) is None

    async with manual_dispatch() as restarted:
        assert await restarted.resume(run_id) == "running"
        preparation = await restarted.claim(("search.run",), run_id=run_id)
        assert preparation is not None and preparation.ordinal == 1
        await restarted.prepare(preparation, Candidate((left, third)))
        second = await restarted.claim(("backtest.execute",), run_id=run_id)
        assert second is not None and second.ordinal == 1
        assert await restarted.record_failure(second, "second candidate rejected")
        finished = await restarted.read(run_id)
        assert (finished["status"], finished["tested"], finished["stop_reason"]) == (
            "completed",
            2,
            "no_improvement",
        )
        assert await restarted.claim(("search.run", "backtest.execute"), run_id=run_id) is None


@pytest.mark.asyncio
async def test_concurrent_workers_claim_a_job_once() -> None:
    async with manual_dispatch() as repository:
        run_id = await repository.create(request(), "test-dataset")

    async def claim() -> UUID | None:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            job = await SearchRepository(connection).claim(("search.run",), run_id=run_id)
            return job.token if job else None

    tokens = await asyncio.gather(claim(), claim())
    assert tokens.count(None) >= 1
    async with manual_dispatch() as repository:
        cursor = await repository.connection.execute(
            "SELECT attempts, token FROM jobs WHERE run_id = %s", (run_id,)
        )
        rows = await cursor.fetchall()
        assert len(rows) == 1 and rows[0][0] == 1
        assert rows[0][1] is not None
        for token in tokens:
            assert token is None or token == rows[0][1]
        await repository.connection.execute(
            "UPDATE search_runs SET status = 'completed' WHERE id = %s", (run_id,)
        )


@pytest.mark.asyncio
async def test_duration_limit_blocks_claims_and_completes_the_run() -> None:
    spec = request()
    spec.max_candidates = None
    spec.max_duration_seconds = 1
    async with manual_dispatch() as repository:
        run_id = await repository.create(spec, "test-dataset")
        await repository.connection.execute(
            "UPDATE search_runs SET elapsed_seconds = 1 WHERE id = %s", (run_id,)
        )
        assert await repository.claim(("search.run",), run_id=run_id) is None
        await repository.maintain()
        state = await repository.read(run_id)
        assert (state["status"], state["tested"], state["stop_reason"]) == (
            "completed",
            0,
            "max_duration",
        )


@pytest.mark.asyncio
async def test_dispatch_gives_each_eligible_kind_a_turn() -> None:
    spec = request()
    candidate = Candidate(tuple((ref.strategy_definition_id, 1) for ref in spec.strategies))
    async with manual_dispatch() as repository:
        prepared = []
        for _ in range(2):
            run_id = await repository.create(spec, "test-dataset")
            prepared.append(run_id)
            job = await repository.claim(("search.run",), run_id=run_id)
            assert job is not None
            await repository.prepare(job, candidate)
        control_run = await repository.create(spec, "test-dataset")
        try:
            first = await repository.claim(("search.run", "backtest.execute"))
            second = await repository.claim(("search.run", "backtest.execute"))
            assert first is not None and first.kind == "backtest.execute"
            assert second is not None and second.kind == "search.run"
            assert second.run_id == control_run
        finally:
            for run_id in (*prepared, control_run):
                await repository.connection.execute(
                    "UPDATE search_runs SET status = 'completed' WHERE id = %s", (run_id,)
                )


@pytest.mark.asyncio
async def test_search_api_dispatches_and_exposes_a_reproducible_experiment() -> None:
    spec = request()
    registry = create_default_registry()
    definitions = [
        StrategyDefinition.create(
            "moving_average",
            f"Search MA {uuid4()}",
            {"fast_window": 1, "slow_window": slow_window},
            registry.parameter_schema("moving_average"),
        )
        for slow_window in (2, 3)
    ]
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = StrategyDefinitionRepository(connection)
        for definition in definitions:
            await repository.add(definition)

    with connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        for index, price in enumerate((100, 110, 120, 130, 90, 80, 70, 60)):
            repository.upsert(
                Candle(
                    spec.symbol,
                    spec.timeframe,
                    spec.start + timedelta(minutes=index),
                    Decimal(price),
                    Decimal(price),
                    Decimal(price),
                    Decimal(price),
                    None,
                    True,
                )
            )

    spec.strategies = [
        StrategyReference(strategy_definition_id=definition.strategy_id, strategy_version=1)
        for definition in definitions
    ]
    spec.max_candidates = 1
    async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=5) as api:
        payload = spec.model_dump(mode="json")
        rejected = await api.post("/api/search-runs", json={**payload, "max_candidates": None})
        assert rejected.status_code == 400
        started = await api.post("/api/search-runs", json=payload)
        assert started.status_code == 202, started.text
        run = started.json()["id"]
        async with asyncio.timeout(12):
            while True:
                response = await api.get(f"/api/search-runs/{run}")
                assert response.status_code == 200
                state = response.json()
                if state["status"] in {"completed", "failed"}:
                    break
                await asyncio.sleep(0.05)
        assert (state["status"], state["tested"], state["failed"], state["stop_reason"]) == (
            "completed",
            1,
            0,
            "max_candidates",
        ), state
        items = state["candidates"]
        assert len(items) == 1
        experiment = await api.get(f"/api/experiments/{items[0]['experiment_id']}")
        assert experiment.status_code == 200
        inputs = experiment.json()["inputs"]
        assert inputs["seed"] == spec.seed
        assert inputs["dataset_hash"] == state["dataset_hash"]
        assert inputs["strategy_version"] == 1
        assert inputs["engine_version"] and inputs["code_revision"]
        assert {child["strategy_id"] for child in inputs["parameters"]["children"]} == {
            str(definition.strategy_id) for definition in definitions
        }
        ranked = await api.get(
            "/api/leaderboard",
            params={field: payload[field] for field in ("symbol", "timeframe", "start", "end")},
        )
        assert ranked.status_code == 200
        assert items[0]["experiment_id"] in {entry["experiment_id"] for entry in ranked.json()}
