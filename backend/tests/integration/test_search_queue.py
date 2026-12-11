from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg import AsyncConnection

from lab.backtest.experiments import dataset_hash
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.search.orchestration import SearchOrchestrator
from lab.search.queue import PostgresJobQueue
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository

CONTROLLED_NOW = datetime(2030, 1, 1, tzinfo=UTC)


async def create_run(
    queue: PostgresJobQueue,
    *,
    run_id: UUID | None = None,
    inputs: dict[str, object] | None = None,
    max_candidates: int = 3,
) -> UUID:
    run_id = run_id or uuid4()
    await queue.create_run(
        run_id=run_id,
        seed=17,
        inputs=inputs or {},
        limits={"max_candidates": max_candidates},
    )
    return run_id


async def delete_run(run_id: UUID) -> None:
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
        await connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


def definitions() -> tuple[object, list[StrategyDefinition]]:
    registry = create_default_registry()
    values = [
        StrategyDefinition(
            uuid4(),
            1,
            kind,
            f"durable search {uuid4()}",
            "test",
            parameters,
            registry.parameter_schema(kind),
        )
        for kind, parameters in (
            ("moving_average", {"fast_window": 1, "slow_window": 2}),
            ("rsi", {"period": 2}),
            ("bollinger_bands", {"period": 2}),
        )
    ]
    return registry, values


def search_inputs(
    strategy_definitions: list[StrategyDefinition],
    *,
    start: datetime = datetime(2026, 1, 1, tzinfo=UTC),
    end: datetime = datetime(2026, 1, 1, 0, 4, tzinfo=UTC),
    content_hash: str = "dataset-before-resume",
) -> dict[str, object]:
    return {
        "strategy_versions": [
            {"strategy_id": str(item.strategy_id), "version": item.version}
            for item in strategy_definitions
        ],
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "dataset_hash": content_hash,
        "initial_equity": 1000,
        "fees_bps": 0,
        "slippage_bps": 0,
        "engine_version": "1",
        "code_revision": "task39-test",
    }


@pytest.mark.asyncio
async def test_in_flight_candidate_is_saved_before_pause_is_acknowledged() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            await create_run(queue, run_id=run_id)
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            job_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            claimed = await queue.claim_next("pause-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert claimed is not None and claimed.id == job_id

            assert await queue.request_pause(run_id) == "pause_requested"
            assert (await queue.get_run(run_id))["state"] == "pause_requested"
            assert await queue.complete_candidate(
                job_id,
                worker_id="pause-worker",
                score=0.75,
                failure=None,
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )

            run = await queue.get_run(run_id)
            cursor = await connection.execute(
                """
                SELECT state, payload -> 'outcome' ->> 'score'
                FROM jobs WHERE id = %s
                """,
                (job_id,),
            )
            job = await cursor.fetchone()
            cursor = await connection.execute(
                "SELECT count(*) FROM jobs WHERE run_id = %s AND state = 'queued'",
                (run_id,),
            )

            assert run["state"] == "paused"
            assert run["tested"] == 1
            assert run["best_score"] == 0.75
            assert job == ("succeeded", "0.75")
            assert (await cursor.fetchone())[0] == 0
        finally:
            await connection.commit()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_lost_candidate_is_reclaimed_and_finished_before_pause_completes() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            await create_run(queue, run_id=run_id)
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            job_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            lost_at = CONTROLLED_NOW
            lost_claim = await queue.claim_next("lost-worker", now=lost_at, run_id=run_id)
            assert lost_claim is not None and lost_claim.id == job_id
            assert await queue.request_pause(run_id) == "pause_requested"

            assert (
                await queue.claim_next(
                    "restarted-worker",
                    now=lost_at + timedelta(seconds=31),
                    run_id=run_id,
                )
                is None
            )
            reclaimed = await queue.claim_next(
                "restarted-worker",
                now=lost_at + timedelta(seconds=36),
                run_id=run_id,
            )

            assert reclaimed is not None and reclaimed.id == job_id
            assert reclaimed.attempts == 2
            assert await queue.complete_candidate(
                job_id,
                worker_id="restarted-worker",
                score=0.5,
                failure=None,
                now=lost_at + timedelta(seconds=37),
            )
            run = await queue.get_run(run_id)
            assert run["state"] == "paused"
            assert run["tested"] == 1
            assert run["current_candidate_index"] is None
        finally:
            await connection.commit()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_resume_after_worker_restart_schedules_next_uncompleted_candidate() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    worker_id = "before-restart"
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = StrategyDefinitionRepository(connection)
        for definition in strategy_definitions:
            await repository.add(definition)
        queue = PostgresJobQueue(connection)
        try:
            await create_run(
                queue,
                run_id=run_id,
                inputs=search_inputs(strategy_definitions),
            )
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            first_candidate_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {
                    "members": [
                        {
                            "strategy_id": str(strategy_definitions[0].strategy_id),
                            "version": 1,
                        },
                        {
                            "strategy_id": str(strategy_definitions[1].strategy_id),
                            "version": 1,
                        },
                    ]
                },
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            claimed = await queue.claim_next(worker_id, now=CONTROLLED_NOW, run_id=run_id)
            assert claimed is not None and claimed.id == first_candidate_id
            assert await queue.complete_candidate(
                first_candidate_id,
                worker_id=worker_id,
                score=0.25,
                failure=None,
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )
            assert await queue.request_pause(run_id) == "paused"
            await connection.commit()

            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as restarted:
                queue = PostgresJobQueue(restarted)
                assert (
                    await queue.resume(run_id, now=CONTROLLED_NOW + timedelta(seconds=2))
                    == "running"
                )
                step = await queue.claim_next(
                    "after-restart", now=CONTROLLED_NOW + timedelta(seconds=2), run_id=run_id
                )
                assert step is not None and step.job_class == "search_step"
                assert await SearchOrchestrator(restarted, registry).handle_step(
                    step, worker_id="after-restart", now=CONTROLLED_NOW + timedelta(seconds=2)
                )
                next_candidate = await queue.claim_next(
                    "after-restart", now=CONTROLLED_NOW + timedelta(seconds=2), run_id=run_id
                )

                assert next_candidate is not None
                assert next_candidate.job_class == "candidate_evaluation"
                assert next_candidate.candidate_index == 1
                cursor = await restarted.execute(
                    """
                    SELECT count(*) FROM jobs
                    WHERE run_id = %s AND job_class = 'candidate_evaluation'
                      AND candidate_index = 0 AND state = 'succeeded'
                    """,
                    (run_id,),
                )
                assert (await cursor.fetchone())[0] == 1
        finally:
            await connection.commit()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_exhausted_infrastructure_retries_fail_the_run() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            await create_run(queue, run_id=run_id)
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            job_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )

            start = CONTROLLED_NOW
            for attempt, elapsed in enumerate((0, 5, 35), start=1):
                claimed_at = start + timedelta(seconds=elapsed)
                claimed = await queue.claim_next(
                    f"retry-worker-{attempt}", now=claimed_at, run_id=run_id
                )
                assert claimed is not None and claimed.id == job_id
                result = await queue.retry(
                    job_id,
                    worker_id=f"retry-worker-{attempt}",
                    error=f"transient-{attempt}",
                    now=claimed_at,
                )
                if attempt < 3:
                    assert result == "queued"
                else:
                    assert result == "failed"

            run = await queue.get_run(run_id)
            assert run["state"] == "failed"
            assert run["completed_at"] is not None
            cursor = await connection.execute(
                "SELECT count(*) FROM jobs WHERE run_id = %s AND state IN ('queued', 'running')",
                (run_id,),
            )
            assert (await cursor.fetchone())[0] == 0
        finally:
            await connection.commit()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_candidate_failure_is_recorded_without_stopping_the_run() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            await create_run(queue, run_id=run_id)
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            job_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            claimed = await queue.claim_next("candidate-failure", now=CONTROLLED_NOW, run_id=run_id)
            assert claimed is not None and claimed.id == job_id

            assert await queue.complete_candidate(
                job_id,
                worker_id="candidate-failure",
                score=None,
                failure="invalid candidate parameters",
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )

            run = await queue.get_run(run_id)
            cursor = await connection.execute(
                """
                SELECT state, payload -> 'outcome' ->> 'failure'
                FROM jobs WHERE id = %s
                """,
                (job_id,),
            )
            assert run["state"] == "running"
            assert run["tested"] == 1
            assert run["failure_count"] == 1
            assert await cursor.fetchone() == ("succeeded", "invalid candidate parameters")
            cursor = await connection.execute(
                """
                SELECT count(*) FROM jobs
                WHERE run_id = %s AND job_class = 'search_step' AND state = 'queued'
                """,
                (run_id,),
            )
            assert (await cursor.fetchone())[0] == 1
        finally:
            await connection.commit()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_concurrent_dispatch_is_unique_and_round_robin() -> None:
    run_ids = (uuid4(), uuid4())
    try:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as first_connection:
            async with await AsyncConnection.connect(
                os.environ["DATABASE_URL"]
            ) as second_connection:
                queue = PostgresJobQueue(first_connection)
                for run_id in run_ids:
                    await create_run(queue, run_id=run_id)
                    await first_connection.execute(
                        "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
                    )
                    await queue.enqueue(
                        run_id,
                        "search_step",
                        {},
                        run_after=CONTROLLED_NOW,
                    )
                    await queue.enqueue(
                        run_id,
                        "candidate_evaluation",
                        {"members": []},
                        candidate_index=0,
                        run_after=CONTROLLED_NOW,
                    )
                await first_connection.commit()

                first_two = await asyncio.gather(
                    queue.claim_next("fair-worker-a", now=CONTROLLED_NOW),
                    PostgresJobQueue(second_connection).claim_next(
                        "fair-worker-b", now=CONTROLLED_NOW
                    ),
                )
                assert all(job is not None for job in first_two)
                assert first_two[0].id != first_two[1].id
                assert first_two[0].job_class != first_two[1].job_class
                for worker, job in zip(("fair-worker-a", "fair-worker-b"), first_two, strict=True):
                    assert job is not None
                    assert await queue.acknowledge(job.id, worker_id=worker)

                next_two = [
                    await queue.claim_next("fair-worker-a", now=CONTROLLED_NOW),
                    await queue.claim_next("fair-worker-b", now=CONTROLLED_NOW),
                ]
                assert all(job is not None for job in next_two)
                assert next_two[0].job_class != next_two[1].job_class
    finally:
        for run_id in run_ids:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_stale_search_step_worker_cannot_enqueue_a_candidate() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = StrategyDefinitionRepository(connection)
        for definition in strategy_definitions:
            await repository.add(definition)
        queue = PostgresJobQueue(connection)
        try:
            await create_run(
                queue,
                run_id=run_id,
                inputs=search_inputs(strategy_definitions),
            )
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            step_id = await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            claimed_at = CONTROLLED_NOW
            stale_claim = await queue.claim_next("old-worker", now=claimed_at, run_id=run_id)
            assert stale_claim is not None and stale_claim.id == step_id
            assert (
                await queue.claim_next(
                    "new-worker",
                    now=claimed_at + timedelta(seconds=31),
                    run_id=run_id,
                )
                is None
            )
            current_claim = await queue.claim_next(
                "new-worker",
                now=claimed_at + timedelta(seconds=36),
                run_id=run_id,
            )
            assert current_claim is not None and current_claim.id == step_id

            assert not await SearchOrchestrator(connection, registry).handle_step(
                stale_claim, worker_id="old-worker"
            )
            cursor = await connection.execute(
                """
                SELECT count(*) FROM jobs
                WHERE run_id = %s AND job_class = 'candidate_evaluation'
                """,
                (run_id,),
            )
            assert (await cursor.fetchone())[0] == 0
            assert (await queue.get_run(run_id))["current_candidate_index"] is None
        finally:
            await connection.commit()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_resume_rejects_changed_candles_without_creating_a_misattributed_experiment() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=5)
    history = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(price),
            Decimal(price + 2),
            Decimal(price - 2),
            Decimal(price),
            None,
            True,
        )
        for index, price in enumerate((100, 105, 110, 115, 120))
    ]
    run_inputs = search_inputs(
        strategy_definitions,
        start=start,
        end=history[-1].open_time,
        content_hash=dataset_hash(history),
    )
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = StrategyDefinitionRepository(connection)
        for definition in strategy_definitions:
            await repository.add(definition)
        queue = PostgresJobQueue(connection)
        try:
            with psycopg.connect(os.environ["DATABASE_URL"]) as candle_connection:
                candle_repository = CandleRepository(candle_connection)
                for candle in history:
                    candle_repository.upsert(candle)

            await create_run(queue, run_id=run_id, inputs=run_inputs)
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            first_candidate_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {
                    "members": [
                        {
                            "strategy_id": str(strategy_definitions[0].strategy_id),
                            "version": 1,
                        },
                        {
                            "strategy_id": str(strategy_definitions[1].strategy_id),
                            "version": 1,
                        },
                    ]
                },
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            first_claim = await queue.claim_next("first-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert first_claim is not None and first_claim.id == first_candidate_id
            assert await queue.complete_candidate(
                first_candidate_id,
                worker_id="first-worker",
                score=0.1,
                failure=None,
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )
            assert await queue.request_pause(run_id) == "paused"

            changed = Candle(
                history[0].symbol,
                history[0].timeframe,
                history[0].open_time,
                history[0].open,
                history[0].high,
                history[0].low,
                history[0].close + Decimal(1),
                history[0].volume,
                history[0].is_final,
            )
            with psycopg.connect(os.environ["DATABASE_URL"]) as candle_connection:
                CandleRepository(candle_connection).upsert(changed)

            assert (
                await queue.resume(run_id, now=CONTROLLED_NOW + timedelta(seconds=2)) == "running"
            )
            step = await queue.claim_next(
                "resumed-worker", now=CONTROLLED_NOW + timedelta(seconds=2), run_id=run_id
            )
            assert step is not None and step.job_class == "search_step"
            orchestrator = SearchOrchestrator(connection, registry)
            assert await orchestrator.handle_step(
                step,
                worker_id="resumed-worker",
                now=CONTROLLED_NOW + timedelta(seconds=2),
            )
            candidate = await queue.claim_next(
                "resumed-worker", now=CONTROLLED_NOW + timedelta(seconds=2), run_id=run_id
            )
            assert candidate is not None and candidate.candidate_index == 1

            await connection.commit()
            await orchestrator.handle_candidate(candidate, worker_id="resumed-worker")

            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as observer:
                run = await PostgresJobQueue(observer).get_run(run_id)
                cursor = await observer.execute(
                    """
                    SELECT state, last_error FROM jobs WHERE id = %s
                    """,
                    (candidate.id,),
                )
                job = await cursor.fetchone()
                cursor = await observer.execute(
                    "SELECT count(*) FROM experiments WHERE dataset_hash = %s",
                    (run_inputs["dataset_hash"],),
                )
                assert run["state"] == "failed"
                assert run["stop_reason"] == "dataset_changed"
                assert run["inputs"]["dataset_hash"] == dataset_hash(history)
                assert job == ("failed", "dataset_changed")
                assert (await cursor.fetchone())[0] == 0
        finally:
            await connection.commit()
            await delete_run(run_id)
            with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as candle_connection:
                candle_connection.execute(
                    "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                    "AND open_time >= %s AND open_time <= %s",
                    (start, history[-1].open_time),
                )
