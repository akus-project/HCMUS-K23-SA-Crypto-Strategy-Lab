from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection

from conftest import SYNTHETIC_OWNER
from lab.api import app
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.search.queue import PostgresJobQueue
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository


@pytest.mark.asyncio
async def test_search_run_api_persists_progress_and_pause_resume_state() -> None:
    registry = create_default_registry()
    definitions = [
        StrategyDefinition.create(
            kind,
            f"API search {uuid4()}",
            parameters,
            registry.parameter_schema(kind),
        )
        for kind, parameters in (
            ("moving_average", {"fast_window": 1, "slow_window": 2}),
            ("rsi", {"period": 2}),
        )
    ]
    start = datetime(2020, 2, 2, tzinfo=UTC)
    candles = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(price),
            Decimal(price + 1),
            Decimal(price - 1),
            Decimal(price),
            None,
            True,
        )
        for index, price in enumerate((100, 105, 110, 115, 120))
    ]
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as dispatch:
        await dispatch.execute("SELECT id FROM queue_dispatch_state WHERE id = 1 FOR UPDATE")
        await assert_search_controls(definitions, candles, start)


async def assert_search_controls(
    definitions: list[StrategyDefinition], candles: list[Candle], start: datetime
) -> None:
    run_id: UUID | None = None
    try:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            repository = StrategyDefinitionRepository(connection, owner_id=SYNTHETIC_OWNER)
            for definition in definitions:
                await repository.add(definition)
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            candle_repository = CandleRepository(connection)
            for candle in candles:
                candle_repository.upsert(candle)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/search-runs",
                json={
                    "strategy_versions": [
                        {"strategy_id": str(item.strategy_id), "version": item.version}
                        for item in definitions
                    ],
                    "symbol": "BTCUSDT",
                    "timeframe": "1m",
                    "start": start.isoformat(),
                    "end": candles[-1].open_time.isoformat(),
                    "seed": 17,
                    "initial_equity": 1000,
                    "fees_bps": 0,
                    "slippage_bps": 0,
                    "max_candidates": 2,
                },
            )
            assert response.status_code == 202
            submitted = response.json()
            run_id = UUID(submitted["id"])
            assert submitted["state"] == "queued"
            assert submitted["tested"] == 0
            assert submitted["current_candidate"] is None

            read = await client.get(f"/api/search-runs/{run_id}")
            assert read.status_code == 200
            assert read.json()["state"] == "queued"

            paused = await client.post(f"/api/search-runs/{run_id}/pause")
            assert paused.status_code == 200
            assert paused.json()["state"] == "paused"

            resumed = await client.post(f"/api/search-runs/{run_id}/resume")
            assert resumed.status_code == 200
            assert resumed.json()["state"] == "running"
            assert resumed.json()["tested"] == 0
    finally:
        async with await AsyncConnection.connect(
            os.environ["MIGRATION_DATABASE_URL"]
        ) as connection:
            if run_id is not None:
                await connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time >= %s AND open_time <= %s",
                (start, candles[-1].open_time),
            )


@pytest.mark.asyncio
async def test_parallel_status_separates_reservation_evaluation_and_acceptance() -> None:
    run_id = uuid4()
    now = datetime.now(UTC)
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            queue = PostgresJobQueue(connection)
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs={},
                limits={"max_candidates": 2},
                parallel_window=2,
                owner_id=SYNTHETIC_OWNER,
            )
            await connection.execute(
                """
                UPDATE search_runs SET state = 'running', next_reserved_index = 2,
                    active_since = %s WHERE id = %s
                """,
                (now, run_id),
            )
            for index in range(2):
                await queue.enqueue(
                    run_id,
                    "candidate_evaluation",
                    {"members": []},
                    candidate_index=index,
                    run_after=now,
                )
            first = await queue.claim_next("counter-0", now=now, run_id=run_id)
            second = await queue.claim_next("counter-1", now=now, run_id=run_id)
            assert first is not None and second is not None
            assert second.candidate_index == 1
            assert await queue.stage_parallel_candidate(
                second,
                worker_id="counter-1",
                outcome={"failure": "candidate error"},
                now=now + timedelta(seconds=1),
            )
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/search-runs/{run_id}")
            assert response.status_code == 200
            status = response.json()
            assert {
                key: status[key]
                for key in ("reserved", "evaluated", "accepted", "discarded", "failed")
            } == {
                "reserved": 2,
                "evaluated": 1,
                "accepted": 0,
                "discarded": 0,
                "failed": 0,
            }
            assert status["tested"] == 0
            assert status["failure_count"] == 0
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
            await admin.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
