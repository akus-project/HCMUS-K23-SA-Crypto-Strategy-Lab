from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Event
from time import monotonic
from uuid import UUID, uuid4

import psycopg
import pytest
import pytest_asyncio
from psycopg import AsyncConnection

from lab.backtest.engine import Simulation, simulate
from lab.backtest.evaluation import Metrics, evaluate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    ExperimentRepository,
    dataset_hash,
    source_revision,
)
from lab.leaderboard.persistence import LeaderboardRepository
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.search.orchestration import SearchOrchestrator
from lab.search.queue import DurationHistogram, PostgresJobQueue
from lab.search.result_events import ResultEventRepository
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.composite import CompositeStrategy, MajorityPolicy
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.registry import StrategyRegistry
from lab.strategy.resolution import StrategyDefinitionResolver
from lab.worker_health import WorkerHealth

CONTROLLED_NOW = datetime(2030, 1, 1, tzinfo=UTC)


@pytest_asyncio.fixture
async def rollback_run_id() -> AsyncIterator[UUID]:
    run_id = uuid4()
    try:
        yield run_id
    finally:
        await delete_run(run_id)


@pytest.mark.asyncio
async def test_result_pointer_and_progress_rollback_with_experiment_before_retry(
    rollback_run_id: UUID,
) -> None:
    run_id = rollback_run_id
    _, available = definitions()
    strategy = available[0]
    start = CONTROLLED_NOW + timedelta(seconds=run_id.int % 100_000)
    end = start + timedelta(days=1)
    context = ("BTCUSDT", "1m", start, end)
    identity = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        str(run_id),
        strategy.strategy_id,
        1,
        strategy.parameters,
        1000,
        0,
        0,
        17,
        ENGINE_VERSION,
        "rollback-fixture",
    )
    result = Simulation((), (1000.0, 1000.0), 1000.0)
    metrics = Metrics(0.1, 10, 0.6, 0.1, 2, 2.0, 1.0)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await StrategyDefinitionRepository(conn).add(strategy)
        queue = PostgresJobQueue(conn)
        await create_run(queue, run_id=run_id)
        await conn.execute("UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,))
        job_id = await queue.enqueue(
            run_id,
            "candidate_evaluation",
            {"members": []},
            candidate_index=0,
            run_after=CONTROLLED_NOW,
        )
        claimed = await queue.claim_next("rollback-worker", now=CONTROLLED_NOW, run_id=run_id)
        assert claimed is not None and claimed.id == job_id
        with pytest.raises(RuntimeError, match="before commit"):
            async with conn.transaction():
                discarded = await ExperimentRepository(conn).add(identity, result, metrics)
                await ResultEventRepository(conn).commit(run_id, 0, discarded, context)
                assert await queue.complete_candidate(
                    job_id,
                    worker_id="rollback-worker",
                    score=0.1,
                    failure=None,
                    experiment_id=discarded,
                    now=CONTROLLED_NOW,
                )
                raise RuntimeError("before commit")
        phantom = await conn.execute(
            "SELECT count(*) FROM experiments WHERE dataset_hash = %s", (str(run_id),)
        )
        assert (await phantom.fetchone())[0] == 0
        event = await conn.execute(
            "SELECT count(*) FROM result_outbox WHERE run_id = %s", (run_id,)
        )
        assert (await event.fetchone())[0] == 0
        assert (await queue.get_run(run_id))["tested"] == 0
        async with conn.transaction():
            accepted = await ExperimentRepository(conn).add(identity, result, metrics)
            assert await ResultEventRepository(conn).commit(run_id, 0, accepted, context) == 1
            assert await queue.complete_candidate(
                job_id,
                worker_id="rollback-worker",
                score=0.1,
                failure=None,
                experiment_id=accepted,
                now=CONTROLLED_NOW,
            )
        assert (await queue.get_run(run_id))["tested"] == 1
        event = await conn.execute(
            "SELECT experiment_id, source_revision FROM result_outbox WHERE run_id = %s", (run_id,)
        )
        assert await event.fetchall() == [(accepted, 1)]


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
        await connection.execute("DELETE FROM result_outbox WHERE run_id = %s", (run_id,))
        await connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


def definitions() -> tuple[StrategyRegistry, list[StrategyDefinition]]:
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
            assert not await queue.complete_candidate(
                job_id,
                worker_id="pause-worker",
                score=0.9,
                failure=None,
                now=CONTROLLED_NOW + timedelta(seconds=2),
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


@pytest.mark.asyncio
async def test_queue_metrics_measure_ready_age_and_distinguish_failure_types() -> None:
    run_id = uuid4()
    observed_at = datetime.now(UTC) + timedelta(seconds=60)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            before = await queue.metrics(now=observed_at)
            await create_run(queue, run_id=run_id)
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            candidate_failure_id = await queue.enqueue(
                run_id, "candidate_evaluation", {"members": []}, candidate_index=0
            )
            infrastructure_failure_id = await queue.enqueue(
                run_id, "search_step", {}, candidate_index=None
            )
            queued_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=1,
                run_after=observed_at - timedelta(seconds=25),
            )
            await connection.execute(
                """
                UPDATE jobs SET state = 'succeeded', attempts = 2,
                    payload = '{"outcome":{"failure":"invalid candidate"}}',
                    created_at = %s, started_at = %s, completed_at = %s
                WHERE id = %s
                """,
                (
                    observed_at - timedelta(seconds=30),
                    observed_at - timedelta(seconds=5),
                    observed_at - timedelta(seconds=3),
                    candidate_failure_id,
                ),
            )
            await connection.execute(
                """
                UPDATE jobs SET state = 'failed', attempts = 3, last_error = 'worker error',
                    created_at = %s, started_at = %s, completed_at = %s
                WHERE id = %s
                """,
                (
                    observed_at - timedelta(seconds=40),
                    observed_at - timedelta(seconds=10),
                    observed_at - timedelta(seconds=6),
                    infrastructure_failure_id,
                ),
            )
            await connection.execute(
                "UPDATE jobs SET created_at = %s, attempts = 1 WHERE id = %s",
                (
                    observed_at
                    - timedelta(
                        seconds=max(
                            120,
                            before.oldest_ready_seconds.get("candidate_evaluation", 0) + 120,
                        )
                    ),
                    queued_id,
                ),
            )
            await connection.commit()

            metrics = await queue.metrics(now=observed_at)

            assert (
                metrics.jobs[("candidate_evaluation", "queued")]
                == before.jobs.get(("candidate_evaluation", "queued"), 0) + 1
            )
            assert (
                metrics.jobs[("candidate_evaluation", "succeeded")]
                == before.jobs.get(("candidate_evaluation", "succeeded"), 0) + 1
            )
            assert (
                metrics.jobs[("search_step", "failed")]
                == before.jobs.get(("search_step", "failed"), 0) + 1
            )
            assert (
                metrics.attempts[("candidate_evaluation", "succeeded")]
                == before.attempts.get(("candidate_evaluation", "succeeded"), 0) + 2
            )
            assert (
                metrics.attempts[("search_step", "failed")]
                == before.attempts.get(("search_step", "failed"), 0) + 3
            )
            assert metrics.oldest_ready_seconds["candidate_evaluation"] == max(
                120, before.oldest_ready_seconds.get("candidate_evaluation", 0) + 120
            )
            assert (
                metrics.candidate_failures["candidate_evaluation"]
                == before.candidate_failures.get("candidate_evaluation", 0) + 1
            )
            assert (
                metrics.infrastructure_failures["search_step"]
                == before.infrastructure_failures.get("search_step", 0) + 1
            )
            assert (
                metrics.durations[("candidate_evaluation", "candidate_failure")].count
                == before.durations.get(
                    ("candidate_evaluation", "candidate_failure"), DurationHistogram((), 0, 0)
                ).count
                + 1
            )
            assert (
                metrics.durations[("search_step", "infrastructure_failure")].count
                == before.durations.get(
                    ("search_step", "infrastructure_failure"), DurationHistogram((), 0, 0)
                ).count
                + 1
            )

            await connection.execute(
                "UPDATE search_runs SET state = 'pause_requested' WHERE id = %s", (run_id,)
            )
            await connection.commit()
            paused_metrics = await queue.metrics(now=observed_at)
            assert paused_metrics.oldest_ready_seconds.get("candidate_evaluation") == (
                before.oldest_ready_seconds.get("candidate_evaluation")
            )
            assert (
                paused_metrics.jobs[("candidate_evaluation", "queued")]
                == metrics.jobs[("candidate_evaluation", "queued")]
            )
        finally:
            await connection.rollback()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_expired_candidate_waits_for_resume_after_pause_request() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            await create_run(queue, run_id=run_id)
            await connection.execute(
                """
                UPDATE search_runs SET state = 'running', started_at = %s, active_since = %s
                WHERE id = %s
                """,
                (CONTROLLED_NOW, CONTROLLED_NOW, run_id),
            )
            job_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            retry_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=1,
                run_after=CONTROLLED_NOW,
            )
            await connection.execute(
                """
                UPDATE jobs SET attempts = 1, created_at = created_at + interval '1 second'
                WHERE id = %s
                """,
                (retry_id,),
            )
            lost_at = CONTROLLED_NOW
            lost_claim = await queue.claim_next("lost-worker", now=lost_at, run_id=run_id)
            assert lost_claim is not None and lost_claim.id == job_id
            assert await queue.request_pause(run_id) == "pause_requested"

            assert (
                await queue.claim_next(
                    "restarted-worker",
                    now=lost_at + timedelta(seconds=1),
                    run_id=run_id,
                )
                is None
            )
            expired_at = lost_at + timedelta(seconds=31)
            assert await queue.claim_next("restarted-worker", now=expired_at, run_id=run_id) is None

            run = await queue.get_run(run_id)
            assert run["state"] == "paused"
            assert run["active_seconds"] == 31
            assert run["active_since"] is None
            cursor = await connection.execute(
                "SELECT state, attempts, run_after FROM jobs WHERE id = %s", (job_id,)
            )
            assert await cursor.fetchone() == (
                "queued",
                1,
                expired_at + timedelta(seconds=5),
            )
            cursor = await connection.execute(
                "SELECT state, attempts FROM jobs WHERE id = %s", (retry_id,)
            )
            assert await cursor.fetchone() == ("queued", 1)
            assert (
                await queue.claim_next(
                    "paused-worker", now=expired_at + timedelta(seconds=1), run_id=run_id
                )
                is None
            )

            resumed_at = expired_at + timedelta(seconds=1)
            assert await queue.resume(run_id, now=resumed_at) == "running"
            resumed_retry = await queue.claim_next("backoff-worker", now=resumed_at, run_id=run_id)
            assert resumed_retry is not None and resumed_retry.id == retry_id
            assert await queue.claim_next("backoff-worker", now=resumed_at, run_id=run_id) is None
            reclaimed = await queue.claim_next(
                "restarted-worker", now=expired_at + timedelta(seconds=36), run_id=run_id
            )
            assert reclaimed is not None and reclaimed.id == job_id
            assert reclaimed.attempts == 2
            assert not await queue.complete_candidate(
                job_id,
                worker_id="lost-worker",
                score=0.9,
                failure=None,
                now=expired_at + timedelta(seconds=37),
            )
            assert await queue.complete_candidate(
                job_id,
                worker_id="restarted-worker",
                score=0.5,
                failure=None,
                now=expired_at + timedelta(seconds=37),
            )
            run = await queue.get_run(run_id)
            assert run["state"] == "running"
            assert run["tested"] == 1
            assert run["active_seconds"] == 31
            assert run["active_since"] == resumed_at
            assert run["current_candidate_index"] is None
        finally:
            await connection.rollback()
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
async def test_expired_candidate_at_retry_limit_fails_during_pause_request() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            await create_run(queue, run_id=run_id)
            await connection.execute(
                """
                UPDATE search_runs SET state = 'running', started_at = %s, active_since = %s
                WHERE id = %s
                """,
                (CONTROLLED_NOW, CONTROLLED_NOW, run_id),
            )
            job_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            for attempt, claimed_at in enumerate(
                (
                    CONTROLLED_NOW,
                    CONTROLLED_NOW + timedelta(seconds=5),
                    CONTROLLED_NOW + timedelta(seconds=35),
                ),
                start=1,
            ):
                claimed = await queue.claim_next(
                    f"retry-worker-{attempt}", now=claimed_at, run_id=run_id
                )
                assert claimed is not None and claimed.id == job_id
                assert claimed.attempts == attempt
                if attempt < 3:
                    assert (
                        await queue.retry(
                            job_id,
                            worker_id=f"retry-worker-{attempt}",
                            error=f"transient-{attempt}",
                            now=claimed_at,
                        )
                        == "queued"
                    )

            pause_at = CONTROLLED_NOW + timedelta(seconds=36)
            assert await queue.request_pause(run_id, now=pause_at) == "pause_requested"
            assert (
                await queue.claim_next(
                    "expired-worker",
                    now=CONTROLLED_NOW + timedelta(seconds=65),
                    run_id=run_id,
                )
                is None
            )

            run = await queue.get_run(run_id)
            cursor = await connection.execute(
                "SELECT state, attempts, last_error FROM jobs WHERE id = %s", (job_id,)
            )
            assert run["state"] == "failed"
            assert run["stop_reason"] == "infrastructure_failure"
            assert await cursor.fetchone() == (
                "failed",
                3,
                "worker lease expired after maximum attempts",
            )
        finally:
            await connection.rollback()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_candidate_retry_acknowledges_pause_and_preserves_backoff() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        try:
            await create_run(queue, run_id=run_id)
            await connection.execute(
                """
                UPDATE search_runs SET state = 'running', started_at = %s, active_since = %s
                WHERE id = %s
                """,
                (CONTROLLED_NOW, CONTROLLED_NOW, run_id),
            )
            job_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            claimed = await queue.claim_next("exception-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert claimed is not None and claimed.id == job_id
            assert claimed.attempts == 1
            assert (
                await queue.request_pause(run_id, now=CONTROLLED_NOW + timedelta(seconds=1))
                == "pause_requested"
            )

            failed_at = CONTROLLED_NOW + timedelta(seconds=2)
            assert (
                await queue.retry(
                    job_id,
                    worker_id="exception-worker",
                    error="candidate evaluation failed",
                    now=failed_at,
                )
                == "queued"
            )

            run = await queue.get_run(run_id)
            cursor = await connection.execute(
                """
                SELECT state, attempts, run_after, lock_owner, lease_expires_at
                FROM jobs WHERE id = %s
                """,
                (job_id,),
            )
            assert run["state"] == "paused"
            assert run["active_seconds"] == 2
            assert run["active_since"] is None
            assert await cursor.fetchone() == (
                "queued",
                1,
                failed_at + timedelta(seconds=5),
                None,
                None,
            )
            assert (
                await queue.claim_next(
                    "paused-worker",
                    now=failed_at + timedelta(seconds=10),
                    run_id=run_id,
                )
                is None
            )

            resumed_at = failed_at + timedelta(seconds=1)
            assert await queue.resume(run_id, now=resumed_at) == "running"
            assert await queue.claim_next("backoff-worker", now=resumed_at, run_id=run_id) is None
            retried = await queue.claim_next(
                "backoff-worker",
                now=failed_at + timedelta(seconds=5),
                run_id=run_id,
            )
            assert retried is not None and retried.id == job_id
            assert retried.attempts == 2
            run = await queue.get_run(run_id)
            assert run["active_seconds"] == 2
            assert run["active_since"] == resumed_at
        finally:
            await connection.rollback()
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_best_score_tracks_total_return_while_leaderboard_uses_composite_score() -> None:
    run_id = uuid4()
    registry = create_default_registry()
    strategy_definition = StrategyDefinition.create(
        "moving_average",
        f"score difference {run_id}",
        {"fast_window": 1, "slow_window": 2},
        registry.parameter_schema("moving_average"),
    )
    start = CONTROLLED_NOW + timedelta(seconds=run_id.int % 3600)
    end = start + timedelta(minutes=1)
    content_hash = f"score-difference-{run_id}"
    inputs = {"dataset_hash": content_hash}
    candidate_a = Metrics(0.2, 200, 0.6, 0.1, 3, 2, 1)
    candidate_b = Metrics(0.3, 300, 0.2, 0.5, 3, 2, 1)
    experiment_ids: list[UUID] = []

    try:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            definitions_repository = StrategyDefinitionRepository(connection)
            await definitions_repository.add(strategy_definition)

            experiment_inputs = ExperimentInput(
                "BTCUSDT",
                "1m",
                start,
                end,
                content_hash,
                strategy_definition.strategy_id,
                1,
                strategy_definition.parameters,
                1000,
                0,
                0,
                17,
                ENGINE_VERSION,
                source_revision(),
            )
            experiments = ExperimentRepository(connection)
            flat_simulation = Simulation((), (1000.0, 1000.0), 1000.0)
            experiment_a = await experiments.add(experiment_inputs, flat_simulation, candidate_a)
            experiment_ids.append(experiment_a)
            experiment_b = await experiments.add(experiment_inputs, flat_simulation, candidate_b)
            experiment_ids.append(experiment_b)

            queue = PostgresJobQueue(connection)
            await create_run(queue, run_id=run_id, inputs=inputs, max_candidates=3)
            await connection.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
            )
            first_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            first = await queue.claim_next("score-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert first is not None and first.id == first_id
            assert await queue.complete_candidate(
                first_id,
                worker_id="score-worker",
                score=candidate_a.total_return,
                failure=None,
                experiment_id=experiment_a,
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )
            step = await queue.claim_next(
                "score-worker", now=CONTROLLED_NOW + timedelta(seconds=2), run_id=run_id
            )
            assert step is not None and step.job_class == "search_step"
            assert await queue.acknowledge(
                step.id, worker_id="score-worker", now=CONTROLLED_NOW + timedelta(seconds=2)
            )
            second_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=1,
                run_after=CONTROLLED_NOW + timedelta(seconds=3),
            )
            second = await queue.claim_next(
                "score-worker", now=CONTROLLED_NOW + timedelta(seconds=3), run_id=run_id
            )
            assert second is not None and second.id == second_id
            assert await queue.complete_candidate(
                second_id,
                worker_id="score-worker",
                score=candidate_b.total_return,
                failure=None,
                experiment_id=experiment_b,
                now=CONTROLLED_NOW + timedelta(seconds=4),
            )

            run = await queue.get_run(run_id)
            leaderboard = LeaderboardRepository(connection)
            await leaderboard.refresh_context("BTCUSDT", "1m", start, end)
            entries = await leaderboard.entries("BTCUSDT", "1m", start, end)

        assert run["best_score"] == pytest.approx(0.3)
        assert [entry.experiment_id for entry in entries] == [experiment_a, experiment_b]
        assert [entry.score for entry in entries] == pytest.approx([66, 36.5])
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await cleanup.execute("DELETE FROM result_outbox WHERE run_id = %s", (run_id,))
            await cleanup.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
            if experiment_ids:
                await cleanup.execute(
                    "DELETE FROM leaderboard_entries WHERE experiment_id = ANY(%s)",
                    (experiment_ids,),
                )
                await cleanup.execute(
                    "DELETE FROM trades WHERE experiment_id = ANY(%s)", (experiment_ids,)
                )
                await cleanup.execute(
                    "DELETE FROM experiments WHERE id = ANY(%s)", (experiment_ids,)
                )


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
async def test_parallel_reservation_is_bounded_and_shared_between_two_runs() -> None:
    run_ids = (uuid4(), uuid4())
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(connection).add(definition)
        queue = PostgresJobQueue(connection)
        try:
            for run_id in run_ids:
                await queue.create_run(
                    run_id=run_id,
                    seed=17,
                    inputs=search_inputs(strategy_definitions),
                    limits={"max_candidates": 8},
                    parallel_window=4,
                )
                await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
                step = await queue.claim_next("coordinator", now=CONTROLLED_NOW, run_id=run_id)
                assert step is not None and step.job_class == "search_step"
                assert await SearchOrchestrator(connection, registry).handle_step(
                    step, worker_id="coordinator", now=CONTROLLED_NOW
                )
            cursor = await connection.execute(
                """
                SELECT run_id, count(*), min(candidate_index), max(candidate_index)
                FROM jobs WHERE run_id = ANY(%s) AND job_class = 'candidate_evaluation'
                GROUP BY run_id
                """,
                (list(run_ids),),
            )
            assert {row[0]: row[1:] for row in await cursor.fetchall()} == {
                run_ids[0]: (4, 0, 3),
                run_ids[1]: (4, 0, 3),
            }
            claimed = [
                await queue.claim_next(f"evaluation-{index}", now=CONTROLLED_NOW)
                for index in range(8)
            ]
            assert all(
                job is not None and job.job_class == "candidate_evaluation" for job in claimed
            )
            assert {job.run_id for job in claimed} == set(run_ids)
            assert len({job.run_id for job in claimed[::2]}) == 1
            assert len({job.run_id for job in claimed[1::2]}) == 1
            assert await queue.claim_next("overflow", now=CONTROLLED_NOW) is None
        finally:
            for run_id in run_ids:
                await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_global_cap_frees_only_expired_or_completed_leases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SEARCH_GLOBAL_ACTIVE_EVALUATIONS", "2")
    run_ids = (uuid4(), uuid4())
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            queue = PostgresJobQueue(connection)
            for run_id in run_ids:
                await queue.create_run(
                    run_id=run_id,
                    seed=17,
                    inputs={},
                    limits={"max_candidates": 8},
                    parallel_window=4,
                )
                await connection.execute(
                    "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
                )
                for index in range(4):
                    await queue.enqueue(
                        run_id,
                        "candidate_evaluation",
                        {"members": []},
                        candidate_index=index,
                        run_after=CONTROLLED_NOW,
                    )
            first = await queue.claim_next("first", now=CONTROLLED_NOW)
            second = await queue.claim_next("second", now=CONTROLLED_NOW)
            assert first is not None and second is not None
            assert first.run_id != second.run_id
            assert await queue.claim_next("third", now=CONTROLLED_NOW) is None
            assert await queue.acknowledge(first.id, worker_id="first", now=CONTROLLED_NOW)
            admitted = await queue.claim_next("third", now=CONTROLLED_NOW)
            assert admitted is not None and admitted.run_id == first.run_id
    finally:
        for run_id in run_ids:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_serial_opt_out_retains_legacy_dispatch_without_parallel_global_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SEARCH_GLOBAL_ACTIVE_EVALUATIONS", "1")
    run_ids = (uuid4(), uuid4(), uuid4())
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as conn:
            queue = PostgresJobQueue(conn)
            for run_id in run_ids[:2]:
                await create_run(queue, run_id=run_id, max_candidates=2)
                await conn.execute(
                    "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
                )
                await queue.enqueue(
                    run_id,
                    "candidate_evaluation",
                    {"members": []},
                    candidate_index=0,
                    run_after=CONTROLLED_NOW,
                )
            await queue.create_run(
                run_id=run_ids[2],
                seed=17,
                inputs={},
                limits={"max_candidates": 2},
                parallel_window=2,
            )
            await conn.execute(
                "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_ids[2],)
            )
            await queue.enqueue(
                run_ids[2],
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=CONTROLLED_NOW,
            )
            parallel = await queue.claim_next("parallel", now=CONTROLLED_NOW, run_id=run_ids[2])
            assert parallel is not None and parallel.run_id == run_ids[2]
            assert (await queue.get_run(run_ids[0]))["parallel_window"] is None
            assert (await queue.get_run(run_ids[2]))["parallel_window"] == 2
            for worker, run_id in (("serial-a", run_ids[0]), ("serial-b", run_ids[1])):
                claimed = await queue.claim_next(worker, now=CONTROLLED_NOW, run_id=run_id)
                assert claimed is not None and claimed.run_id == run_id
    finally:
        for run_id in run_ids:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_expired_parallel_lease_does_not_deadlock_a_locked_pause_run() -> None:
    run_id = uuid4()
    try:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as pause_conn:
            async with await AsyncConnection.connect(
                os.environ["DATABASE_URL"], autocommit=True
            ) as claim_conn:
                queue = PostgresJobQueue(claim_conn)
                await queue.create_run(
                    run_id=run_id,
                    seed=17,
                    inputs={},
                    limits={"max_candidates": 4},
                    parallel_window=4,
                )
                await claim_conn.execute(
                    "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
                )
                job_id = await queue.enqueue(
                    run_id,
                    "candidate_evaluation",
                    {"members": []},
                    candidate_index=0,
                    run_after=CONTROLLED_NOW,
                )
                assert (
                    await queue.claim_next("expired-owner", now=CONTROLLED_NOW, run_id=run_id)
                    is not None
                )
                await claim_conn.execute("UPDATE jobs SET attempts = 3 WHERE id = %s", (job_id,))
                await pause_conn.execute(
                    "SELECT id FROM search_runs WHERE id = %s FOR UPDATE", (run_id,)
                )
                async with asyncio.timeout(2):
                    assert (
                        await queue.claim_next(
                            "recovery-owner",
                            now=CONTROLLED_NOW + timedelta(seconds=31),
                            run_id=run_id,
                        )
                        is None
                    )
    finally:
        await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_completion_stages_out_of_order_without_exposing_experiments() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=9)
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
        for index, price in enumerate((100, 110, 120, 110, 100, 110, 120, 110))
    ]
    with psycopg.connect(os.environ["DATABASE_URL"]) as candle_connection:
        for candle in history:
            CandleRepository(candle_connection).upsert(candle)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(
                    strategy_definitions,
                    start=start,
                    end=history[-1].open_time,
                    content_hash=dataset_hash(history),
                ),
                limits={"max_candidates": 2},
                parallel_window=2,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            orchestrator = SearchOrchestrator(conn, registry)
            step = await queue.claim_next("stage-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            assert await orchestrator.handle_step(
                step, worker_id="stage-worker", now=CONTROLLED_NOW
            )
            jobs = [
                await queue.claim_next(f"stage-worker-{index}", now=CONTROLLED_NOW, run_id=run_id)
                for index in range(2)
            ]
            assert all(job is not None for job in jobs)
            assert [job.candidate_index for job in jobs] == [0, 1]
            assert await orchestrator.handle_candidate(
                jobs[1], worker_id="stage-worker-1", now=CONTROLLED_NOW + timedelta(seconds=1)
            )
            assert (await queue.get_run(run_id))["tested"] == 0
            cursor = await conn.execute(
                """
                SELECT count(*) FROM experiments AS e
                JOIN strategy_definitions AS d
                  ON d.strategy_id = e.strategy_definition_id
                WHERE d.name LIKE %s
                """,
                (f"search-{run_id}-%",),
            )
            assert (await cursor.fetchone())[0] == 0
            pending_events = await conn.execute(
                "SELECT count(*) FROM result_outbox WHERE run_id = %s", (run_id,)
            )
            assert (await pending_events.fetchone())[0] == 0
            assert await orchestrator.handle_candidate(
                jobs[0], worker_id="stage-worker-0", now=CONTROLLED_NOW + timedelta(seconds=2)
            )
            run = await queue.get_run(run_id)
            assert run["tested"] == 2
            assert run["next_candidate_index"] == 2
            cursor = await conn.execute(
                """
                SELECT d.name FROM experiments AS e
                JOIN strategy_definitions AS d
                  ON d.strategy_id = e.strategy_definition_id
                WHERE d.name LIKE %s ORDER BY d.name
                """,
                (f"search-{run_id}-%",),
            )
            assert [row[0] for row in await cursor.fetchall()] == [
                f"search-{run_id}-0",
                f"search-{run_id}-1",
            ]
            events = await conn.execute(
                """
                SELECT candidate_index, source_revision, experiment_id, event_type,
                       schema_version, event_id, occurred_at
                FROM result_outbox WHERE run_id = %s ORDER BY candidate_index
                """,
                (run_id,),
            )
            committed = await events.fetchall()
            assert [(row[0], row[1], row[3], row[4]) for row in committed] == [
                (0, 1, "ResultCommitted", 1),
                (1, 2, "ResultCommitted", 1),
            ]
            assert all(row[2] is not None for row in committed)
            assert all(row[5] is not None and row[6].tzinfo is not None for row in committed)
            columns = await conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'result_outbox'"
            )
            assert {row[0] for row in await columns.fetchall()} == {
                "event_id",
                "event_type",
                "schema_version",
                "run_id",
                "candidate_index",
                "experiment_id",
                "symbol",
                "timeframe",
                "dataset_start",
                "dataset_end",
                "source_revision",
                "occurred_at",
                "owner_id",
                "published_at",
                "lease_owner",
                "lease_expires_at",
                "delivery_attempts",
                "stream_entry_id",
            }
            assert not await orchestrator.handle_candidate(
                jobs[0], worker_id="stage-worker-0", now=CONTROLLED_NOW + timedelta(seconds=3)
            )
            remaining = await conn.execute(
                "SELECT count(*) FROM result_outbox WHERE run_id = %s", (run_id,)
            )
            assert (await remaining.fetchone())[0] == 2
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_terminal_failure_stops_in_index_order_and_discards_staged_suffix() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions),
                limits={"max_no_improvement": 1},
                parallel_window=4,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            orchestrator = SearchOrchestrator(conn, registry)
            step = await queue.claim_next("failure-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            assert await orchestrator.handle_step(
                step, worker_id="failure-worker", now=CONTROLLED_NOW
            )
            jobs = [
                await queue.claim_next(f"failure-{index}", now=CONTROLLED_NOW, run_id=run_id)
                for index in range(2)
            ]
            assert all(job is not None for job in jobs)
            assert await queue.stage_parallel_candidate(
                jobs[1],
                worker_id="failure-1",
                outcome={"failure": "candidate-1"},
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )
            async with conn.transaction():
                await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=1))
            assert (await queue.get_run(run_id))["tested"] == 0
            assert await queue.stage_parallel_candidate(
                jobs[0],
                worker_id="failure-0",
                outcome={"failure": "candidate-0"},
                now=CONTROLLED_NOW + timedelta(seconds=2),
            )
            async with conn.transaction():
                await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=2))
            run = await queue.get_run(run_id)
            assert (run["state"], run["stop_reason"], run["tested"], run["failure_count"]) == (
                "completed",
                "no_improvement",
                1,
                1,
            )
            assert run["stop_before_index"] == 1
            cursor = await conn.execute(
                """
                SELECT candidate_index, state FROM jobs
                WHERE run_id = %s AND job_class = 'candidate_evaluation'
                ORDER BY candidate_index
                """,
                (run_id,),
            )
            assert (await cursor.fetchall())[:2] == [(0, "succeeded"), (1, "discarded")]
            assert not await queue.stage_parallel_candidate(
                jobs[1],
                worker_id="failure-1",
                outcome={"failure": "late"},
                now=CONTROLLED_NOW + timedelta(seconds=3),
            )
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_staged_candidate_is_accepted_after_coordinator_restart() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions),
                limits={"max_candidates": 1},
                parallel_window=1,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("first-process", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            assert await SearchOrchestrator(conn, registry).handle_step(
                step, worker_id="first-process", now=CONTROLLED_NOW
            )
            candidate = await queue.claim_next("first-process", now=CONTROLLED_NOW, run_id=run_id)
            assert candidate is not None
            assert await queue.stage_parallel_candidate(
                candidate,
                worker_id="first-process",
                outcome={"failure": "candidate failure"},
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )
            assert (await queue.get_run(run_id))["tested"] == 0
            async with await AsyncConnection.connect(
                os.environ["DATABASE_URL"], autocommit=True
            ) as restarted:
                recovered_queue = PostgresJobQueue(restarted)
                recovered_step = await recovered_queue.claim_next(
                    "restarted-process", now=CONTROLLED_NOW + timedelta(seconds=2), run_id=run_id
                )
                assert recovered_step is not None
                assert await SearchOrchestrator(restarted, registry).handle_step(
                    recovered_step,
                    worker_id="restarted-process",
                    now=CONTROLLED_NOW + timedelta(seconds=2),
                )
                recovered_run = await recovered_queue.get_run(run_id)
                assert (
                    recovered_run["state"],
                    recovered_run["tested"],
                    recovered_run["failure_count"],
                ) == ("completed", 1, 1)
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_worker_process_crash_recovers_expired_lease_without_duplicate_acceptance(
    tmp_path: Path,
) -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    start = datetime(2032, 1, 1, tzinfo=UTC) + timedelta(minutes=run_id.int % 500_000)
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
        for index, price in enumerate((100, 102, 107, 110, 96, 92, 100, 105, 112, 99))
    ]
    first: asyncio.subprocess.Process | None = None
    replacement: asyncio.subprocess.Process | None = None
    environment = {
        **os.environ,
        "DATABASE_URL": os.environ.get("SEARCH_DATABASE_URL", os.environ["DATABASE_URL"]),
        "LAB_WORKLOAD_ROLE": "search",
        "NEWS_COLLECTOR_ENABLED": "0",
    }
    first_log = tmp_path / "first-worker.log"
    replacement_log = tmp_path / "replacement-worker.log"
    try:
        with psycopg.connect(os.environ["DATABASE_URL"]) as candles:
            repository = CandleRepository(candles)
            for candle in history:
                repository.upsert(candle)
        with psycopg.connect(os.environ["DATABASE_URL"]) as candles:
            assert dataset_hash(
                CandleRepository(candles).history("BTCUSDT", "1m", start, history[-1].open_time)
            ) == dataset_hash(history)
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            for definition in strategy_definitions:
                await StrategyDefinitionRepository(connection).add(definition)
            queue = PostgresJobQueue(connection)
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(
                    strategy_definitions,
                    start=start,
                    end=history[-1].open_time,
                    content_hash=dataset_hash(history),
                ),
                limits={"max_candidates": 2},
                parallel_window=2,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=datetime.now(UTC))
            step = await queue.claim_next("setup", run_id=run_id)
            assert step is not None and step.job_class == "search_step"
            assert await SearchOrchestrator(connection, registry).handle_step(
                step, worker_id="setup"
            )
            cursor = await connection.execute(
                """
                SELECT candidate_index, id, state FROM jobs
                WHERE run_id = %s AND job_class = 'candidate_evaluation'
                ORDER BY candidate_index
                """,
                (run_id,),
            )
            reserved = await cursor.fetchall()
            assert [row[0] for row in reserved] == [0, 1]
            assert [row[2] for row in reserved] == ["queued", "queued"]

            with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as blocker:
                blocker.execute("LOCK TABLE candles IN ACCESS EXCLUSIVE MODE")
                with first_log.open("w") as log:
                    first = await asyncio.create_subprocess_exec(
                        sys.executable,
                        "-m",
                        "lab.worker",
                        env=environment,
                        stdout=log,
                        stderr=asyncio.subprocess.STDOUT,
                    )
                async with asyncio.timeout(20):
                    while True:
                        cursor = await connection.execute(
                            """
                            SELECT state, lock_owner, lease_expires_at, attempts
                            FROM jobs WHERE id = %s
                            """,
                            (reserved[0][1],),
                        )
                        claimed = await cursor.fetchone()
                        if claimed is not None and claimed[0] == "running":
                            break
                        assert first.returncode is None, first_log.read_text()
                        await asyncio.sleep(0.05)
                assert claimed[1] is not None and claimed[2] is not None
                assert claimed[3] == 1
                first.kill()
                await asyncio.wait_for(first.wait(), timeout=5)
                assert first.returncode != 0
                blocker.rollback()

            async with asyncio.timeout(40):
                while datetime.now(UTC) <= claimed[2]:
                    await asyncio.sleep(0.1)
            with replacement_log.open("w") as log:
                replacement = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "lab.worker",
                    env=environment,
                    stdout=log,
                    stderr=asyncio.subprocess.STDOUT,
                )
            async with asyncio.timeout(35):
                while True:
                    run = await queue.get_run(run_id)
                    if run["state"] in ("completed", "failed"):
                        break
                    assert replacement.returncode is None, replacement_log.read_text()
                    await asyncio.sleep(0.1)
            cursor = await connection.execute(
                "SELECT candidate_index, state, attempts, last_error FROM jobs "
                "WHERE run_id = %s ORDER BY candidate_index NULLS FIRST",
                (run_id,),
            )
            job_states = await cursor.fetchall()
            assert (run["state"], run["tested"], run["accepted"], run["failed"]) == (
                "completed",
                2,
                2,
                0,
            ), (run["stop_reason"], job_states, replacement_log.read_text())
            cursor = await connection.execute(
                """
                SELECT candidate_index, id, attempts,
                       payload::jsonb #>> '{outcome,experiment_id}'
                FROM jobs WHERE run_id = %s AND job_class = 'candidate_evaluation'
                ORDER BY candidate_index
                """,
                (run_id,),
            )
            jobs = await cursor.fetchall()
            assert [row[:3] for row in jobs] == [
                (0, reserved[0][1], 2),
                (1, reserved[1][1], 1),
            ]
            assert len({row[3] for row in jobs}) == 2
            assert all(row[3] is not None for row in jobs)
            cursor = await connection.execute(
                "SELECT count(*) FROM experiments WHERE id = ANY(%s)",
                ([row[3] for row in jobs],),
            )
            assert (await cursor.fetchone())[0] == 2
    finally:
        for process in (first, replacement):
            if process is not None and process.returncode is None:
                process.kill()
                await asyncio.wait_for(process.wait(), timeout=5)
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            cursor = await cleanup.execute(
                """
                SELECT (payload::jsonb #>> '{outcome,experiment_id}')::uuid
                FROM jobs
                WHERE run_id = %s AND job_class = 'candidate_evaluation'
                  AND payload::jsonb #>> '{outcome,experiment_id}' IS NOT NULL
                """,
                (run_id,),
            )
            experiment_ids = [row[0] for row in await cursor.fetchall()]
            await cleanup.execute("DELETE FROM result_outbox WHERE run_id = %s", (run_id,))
            await cleanup.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
            if experiment_ids:
                await cleanup.execute(
                    "DELETE FROM leaderboard_entries WHERE experiment_id = ANY(%s)",
                    (experiment_ids,),
                )
                await cleanup.execute(
                    "DELETE FROM trades WHERE experiment_id = ANY(%s)", (experiment_ids,)
                )
                await cleanup.execute(
                    "DELETE FROM experiments WHERE id = ANY(%s)", (experiment_ids,)
                )
            await cleanup.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time BETWEEN %s AND %s",
                (start, history[-1].open_time),
            )


@pytest.mark.asyncio
async def test_parallel_deadline_preserves_prefix_and_discards_unfinished_suffix() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions),
                limits={"max_duration_seconds": 5},
                parallel_window=4,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("time-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            orchestrator = SearchOrchestrator(conn, registry)
            assert await orchestrator.handle_step(step, worker_id="time-worker", now=CONTROLLED_NOW)
            earlier = await queue.claim_next("time-0", now=CONTROLLED_NOW, run_id=run_id)
            later = await queue.claim_next("time-1", now=CONTROLLED_NOW, run_id=run_id)
            assert earlier is not None and later is not None
            assert await queue.stage_parallel_candidate(
                earlier,
                worker_id="time-0",
                outcome={"failure": "candidate failure"},
                now=CONTROLLED_NOW + timedelta(seconds=3),
            )
            await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=3))
            assert (await queue.get_run(run_id))["tested"] == 1
            assert await orchestrator._stop_at_deadline(
                later, worker_id="time-1", now=CONTROLLED_NOW + timedelta(seconds=6)
            )
            run = await queue.get_run(run_id)
            assert (run["state"], run["stop_reason"], run["tested"]) == (
                "completed",
                "max_duration",
                1,
            )
            assert run["duration_cutoff_at"] == CONTROLLED_NOW + timedelta(seconds=5)
            assert run["stop_before_index"] == 1
            assert run["discarded"] >= 1
            assert not await queue.stage_parallel_candidate(
                later,
                worker_id="time-1",
                outcome={"failure": "late"},
                now=CONTROLLED_NOW + timedelta(seconds=7),
            )
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_restarted_acceptance_records_active_duration_cutoff() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions),
                limits={"max_duration_seconds": 5},
                parallel_window=2,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("deadline", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            orchestrator = SearchOrchestrator(conn, registry)
            assert await orchestrator.handle_step(step, worker_id="deadline", now=CONTROLLED_NOW)
            job = await queue.claim_next("deadline", now=CONTROLLED_NOW, run_id=run_id)
            assert job is not None
            assert await queue.stage_parallel_candidate(
                job,
                worker_id="deadline",
                outcome={"failure": "candidate error"},
                now=CONTROLLED_NOW + timedelta(seconds=3),
            )
            await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=6))
            run = await queue.get_run(run_id)
            assert (run["state"], run["stop_reason"], run["tested"]) == (
                "completed",
                "max_duration",
                1,
            )
            assert run["duration_cutoff_at"] == CONTROLLED_NOW + timedelta(seconds=5)
            assert run["stop_before_index"] == 1
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_restarted_acceptance_discards_result_after_duration_cutoff() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions),
                limits={"max_duration_seconds": 5},
                parallel_window=2,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("deadline", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            orchestrator = SearchOrchestrator(conn, registry)
            assert await orchestrator.handle_step(step, worker_id="deadline", now=CONTROLLED_NOW)
            job = await queue.claim_next("deadline", now=CONTROLLED_NOW, run_id=run_id)
            assert job is not None
            assert await queue.stage_parallel_candidate(
                job,
                worker_id="deadline",
                outcome={"failure": "too late"},
                now=CONTROLLED_NOW + timedelta(seconds=6),
            )
            await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=6))
            run = await queue.get_run(run_id)
            assert (run["state"], run["stop_reason"], run["tested"]) == (
                "completed",
                "max_duration",
                0,
            )
            assert run["duration_cutoff_at"] == CONTROLLED_NOW + timedelta(seconds=5)
            assert run["stop_before_index"] == 0
            assert run["discarded"] == 2
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_restarted_acceptance_keeps_contiguous_results_before_cutoff() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions),
                limits={"max_duration_seconds": 5},
                parallel_window=2,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("deadline", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            orchestrator = SearchOrchestrator(conn, registry)
            assert await orchestrator.handle_step(step, worker_id="deadline", now=CONTROLLED_NOW)
            jobs = [
                await queue.claim_next(f"deadline-{index}", now=CONTROLLED_NOW, run_id=run_id)
                for index in range(2)
            ]
            assert all(job is not None for job in jobs)
            for index in (1, 0):
                assert await queue.stage_parallel_candidate(
                    jobs[index],
                    worker_id=f"deadline-{index}",
                    outcome={"failure": "evaluated before cutoff"},
                    now=CONTROLLED_NOW + timedelta(seconds=3 + index),
                )
            await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=6))
            run = await queue.get_run(run_id)
            assert (run["state"], run["stop_reason"], run["tested"]) == (
                "completed",
                "max_duration",
                2,
            )
            assert run["duration_cutoff_at"] == CONTROLLED_NOW + timedelta(seconds=5)
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_pause_drains_two_leases_without_refilling() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions),
                limits={"max_candidates": 8},
                parallel_window=2,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("pause-coordinator", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            orchestrator = SearchOrchestrator(conn, registry)
            assert await orchestrator.handle_step(
                step, worker_id="pause-coordinator", now=CONTROLLED_NOW
            )
            jobs = [
                await queue.claim_next(f"pause-{index}", now=CONTROLLED_NOW, run_id=run_id)
                for index in range(2)
            ]
            assert all(job is not None for job in jobs)
            assert (
                await queue.request_pause(run_id, now=CONTROLLED_NOW + timedelta(seconds=1))
                == "pause_requested"
            )
            assert await queue.stage_parallel_candidate(
                jobs[1],
                worker_id="pause-1",
                outcome={"failure": "candidate-1"},
                now=CONTROLLED_NOW + timedelta(seconds=2),
            )
            await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=2))
            assert (await queue.get_run(run_id))["state"] == "pause_requested"
            assert await queue.stage_parallel_candidate(
                jobs[0],
                worker_id="pause-0",
                outcome={"failure": "candidate-0"},
                now=CONTROLLED_NOW + timedelta(seconds=3),
            )
            await orchestrator._accept_parallel(run_id, CONTROLLED_NOW + timedelta(seconds=3))
            run = await queue.get_run(run_id)
            assert (run["state"], run["tested"], run["next_reserved_index"]) == (
                "paused",
                2,
                2,
            )
            assert run["active_seconds"] == pytest.approx(3)
            assert (
                await queue.claim_next(
                    "late-reservation", now=CONTROLLED_NOW + timedelta(seconds=4), run_id=run_id
                )
                is None
            )
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_expired_owner_cannot_stage_after_pause_and_resume() -> None:
    run_id = uuid4()
    now = datetime.now(UTC)
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as conn:
            queue = PostgresJobQueue(conn)
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs={},
                limits={"max_candidates": 2},
                parallel_window=2,
            )
            await conn.execute(
                "UPDATE search_runs SET state = 'running', active_since = %s WHERE id = %s",
                (now, run_id),
            )
            candidate_id = await queue.enqueue(
                run_id,
                "candidate_evaluation",
                {"members": []},
                candidate_index=0,
                run_after=now,
            )
            old = await queue.claim_next("old-owner", now=now, run_id=run_id)
            assert old is not None and old.id == candidate_id
            old_generation = (await queue.get_run(run_id))["run_generation"]
            assert await queue.request_pause(run_id, now=now + timedelta(seconds=1)) == (
                "pause_requested"
            )
            assert (
                await queue.claim_next("reclaimer", now=now + timedelta(seconds=31), run_id=run_id)
                is None
            )
            assert (await queue.get_run(run_id))["state"] == "paused"
            assert await queue.resume(run_id, now=now + timedelta(seconds=60)) == "running"
            assert (await queue.get_run(run_id))["run_generation"] > old_generation
            assert not await queue.stage_parallel_candidate(
                old,
                worker_id="old-owner",
                outcome={"failure": "stale"},
                now=now + timedelta(seconds=60),
            )
            new = await queue.claim_next(
                "new-owner", now=now + timedelta(seconds=60), run_id=run_id
            )
            assert new is not None and new.id == candidate_id
            assert await queue.stage_parallel_candidate(
                new,
                worker_id="new-owner",
                outcome={"failure": "new"},
                now=now + timedelta(seconds=61),
            )
    finally:
        await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_exhausted_candidate_space_finishes_without_refill_loop() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    selected = strategy_definitions[:2]
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in selected:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(selected),
                limits={"max_candidates": 8},
                parallel_window=4,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            orchestrator = SearchOrchestrator(conn, registry)
            step = await queue.claim_next("space", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            assert await orchestrator.handle_step(step, worker_id="space", now=CONTROLLED_NOW)
            candidate = await queue.claim_next("space", now=CONTROLLED_NOW, run_id=run_id)
            assert candidate is not None
            assert await queue.stage_parallel_candidate(
                candidate,
                worker_id="space",
                outcome={"failure": "candidate error"},
                now=CONTROLLED_NOW + timedelta(seconds=1),
            )
            step = await queue.claim_next(
                "space", now=CONTROLLED_NOW + timedelta(seconds=1), run_id=run_id
            )
            assert step is not None and step.job_class == "search_step"
            assert await orchestrator.handle_step(
                step, worker_id="space", now=CONTROLLED_NOW + timedelta(seconds=1)
            )
            run = await queue.get_run(run_id)
            assert (run["state"], run["stop_reason"], run["tested"]) == (
                "completed",
                "space_exhausted",
                1,
            )
            assert (
                await queue.claim_next(
                    "space", now=CONTROLLED_NOW + timedelta(seconds=2), run_id=run_id
                )
                is None
            )
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_frozen_indexed_w1_w4_produce_same_metrics_and_trades() -> None:
    registry, strategy_definitions = definitions()
    run_ids = (uuid4(), uuid4())
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=12)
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
        for index, price in enumerate((100, 102, 107, 110, 96, 92, 100, 105, 112, 99))
    ]
    with psycopg.connect(os.environ["DATABASE_URL"]) as candle_connection:
        for candle in history:
            CandleRepository(candle_connection).upsert(candle)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        orchestrator = SearchOrchestrator(conn, registry)
        results = []
        try:
            for run_id, window in zip(run_ids, (1, 4), strict=True):
                await queue.create_run(
                    run_id=run_id,
                    seed=17,
                    inputs=search_inputs(
                        strategy_definitions,
                        start=start,
                        end=history[-1].open_time,
                        content_hash=dataset_hash(history),
                    ),
                    limits={"max_candidates": 3},
                    parallel_window=window,
                )
                await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
                step = await queue.claim_next("parity", now=CONTROLLED_NOW, run_id=run_id)
                assert step is not None
                assert await orchestrator.handle_step(step, worker_id="parity", now=CONTROLLED_NOW)
            for run_id, window in zip(run_ids, (1, 4), strict=True):
                if window == 4:
                    jobs = [
                        await queue.claim_next(f"parity-{index}", now=CONTROLLED_NOW, run_id=run_id)
                        for index in range(3)
                    ]
                    assert all(
                        job is not None and job.job_class == "candidate_evaluation" for job in jobs
                    )
                    for index in (2, 1, 0):
                        assert await orchestrator.handle_candidate(
                            jobs[index],
                            worker_id=f"parity-{index}",
                            now=CONTROLLED_NOW + timedelta(seconds=index + 1),
                        )
                else:
                    for index in range(3):
                        candidate = await queue.claim_next(
                            "parity", now=CONTROLLED_NOW + timedelta(seconds=index), run_id=run_id
                        )
                        assert (
                            candidate is not None and candidate.job_class == "candidate_evaluation"
                        )
                        assert await orchestrator.handle_candidate(
                            candidate,
                            worker_id="parity",
                            now=CONTROLLED_NOW + timedelta(seconds=index + 1),
                        )
                        if index < 2:
                            step = await queue.claim_next(
                                "parity",
                                now=CONTROLLED_NOW + timedelta(seconds=index + 1),
                                run_id=run_id,
                            )
                            assert step is not None and step.job_class == "search_step"
                            assert await orchestrator.handle_step(
                                step,
                                worker_id="parity",
                                now=CONTROLLED_NOW + timedelta(seconds=index + 1),
                            )
                run = await queue.get_run(run_id)
                assert (run["state"], run["tested"], run["stop_reason"]) == (
                    "completed",
                    3,
                    "max_candidates",
                )
                cursor = await conn.execute(
                    """
                    SELECT j.candidate_index, e.metrics, e.id
                    FROM jobs AS j JOIN experiments AS e
                      ON e.id = (j.payload::jsonb #>> '{outcome,experiment_id}')::uuid
                    WHERE j.run_id = %s AND j.job_class = 'candidate_evaluation'
                    ORDER BY j.candidate_index
                    """,
                    (run_id,),
                )
                snapshots = []
                for candidate_index, metrics, experiment_id in await cursor.fetchall():
                    trade_cursor = await conn.execute(
                        """
                        SELECT seq, side, entry_time, entry_price, exit_time,
                               exit_price, quantity, pnl, fees, exit_reason
                        FROM trades WHERE experiment_id = %s ORDER BY seq
                        """,
                        (experiment_id,),
                    )
                    snapshots.append((candidate_index, metrics, await trade_cursor.fetchall()))
                results.append((run["best_score"], snapshots))
            assert len(results[0][1]) == 3
            assert results[0] == results[1]
            assert results[0][1][0][1] == results[0][1][1][1]
        finally:
            for run_id in run_ids:
                await delete_run(run_id)


@pytest.mark.asyncio
async def test_parallel_changed_dataset_fails_before_staging_an_experiment() -> None:
    run_id = uuid4()
    registry, strategy_definitions = definitions()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategy_definitions, content_hash="missing-dataset"),
                limits={"max_candidates": 4},
                parallel_window=4,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("dataset", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            orchestrator = SearchOrchestrator(conn, registry)
            assert await orchestrator.handle_step(step, worker_id="dataset", now=CONTROLLED_NOW)
            candidate = await queue.claim_next("dataset", now=CONTROLLED_NOW, run_id=run_id)
            assert candidate is not None
            assert await orchestrator.handle_candidate(
                candidate, worker_id="dataset", now=CONTROLLED_NOW
            )
            run = await queue.get_run(run_id)
            assert (run["state"], run["stop_reason"], run["tested"]) == (
                "failed",
                "dataset_changed",
                0,
            )
            assert run["evaluated"] == 0
            cursor = await conn.execute(
                """
                SELECT count(*) FROM experiments AS e
                JOIN strategy_definitions AS d ON d.strategy_id = e.strategy_definition_id
                WHERE d.name LIKE %s
                """,
                (f"search-{run_id}-%",),
            )
            assert (await cursor.fetchone())[0] == 0
        finally:
            await delete_run(run_id)


@pytest.mark.asyncio
async def test_expired_parallel_computation_is_measured_and_cannot_stage(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from lab.strategy.domain import Signal, StrategyContext

    run_id = uuid4()
    registry, strategy_definitions = definitions()
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=14)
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
        for index, price in enumerate((100, 110, 120, 110, 100, 110, 120, 110))
    ]
    started = Event()
    release = Event()
    analyze = CompositeStrategy.analyze

    def slow_candidate(self: CompositeStrategy, context: StrategyContext) -> Signal:
        started.set()
        if not release.wait(10):
            raise AssertionError("slow candidate was never released")
        return analyze(self, context)

    monkeypatch.setattr(CompositeStrategy, "analyze", slow_candidate)
    with psycopg.connect(os.environ["DATABASE_URL"]) as candles:
        for candle in history:
            CandleRepository(candles).upsert(candle)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for definition in strategy_definitions:
            await StrategyDefinitionRepository(conn).add(definition)
        queue = PostgresJobQueue(conn)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(
                    strategy_definitions,
                    start=start,
                    end=history[-1].open_time,
                    content_hash=dataset_hash(history),
                ),
                limits={"max_candidates": 2},
                parallel_window=2,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            orchestrator = SearchOrchestrator(conn, registry)
            step = await queue.claim_next("old-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            assert await orchestrator.handle_step(step, worker_id="old-worker", now=CONTROLLED_NOW)
            candidate = await queue.claim_next("old-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert candidate is not None
            with caplog.at_level(logging.INFO, logger="lab.search.orchestration"):
                compute = asyncio.create_task(
                    orchestrator.handle_candidate(
                        candidate, worker_id="old-worker", now=CONTROLLED_NOW
                    )
                )
                try:
                    assert await asyncio.to_thread(started.wait, 5)
                    async with await AsyncConnection.connect(
                        os.environ["DATABASE_URL"], autocommit=True
                    ) as observer:
                        await PostgresJobQueue(observer).claim_next(
                            "new-worker",
                            now=CONTROLLED_NOW + timedelta(seconds=31),
                            run_id=run_id,
                        )
                finally:
                    release.set()
                assert not await compute
            stale_events = [
                record
                for record in caplog.records
                if record.getMessage() == "parallel_candidate_stale_compute"
            ]
            assert len(stale_events) == 1
            assert stale_events[0].stale_compute_seconds >= 0
            assert (await queue.get_run(run_id))["tested"] == 0
        finally:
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
async def test_search_result_replays_after_reconnect_and_rejects_changed_dataset() -> None:
    run_id = uuid4()
    registry = create_default_registry()
    strategy_definitions = [
        StrategyDefinition.create(
            "moving_average",
            f"replay {uuid4()}",
            {"fast_window": 1, "slow_window": 2},
            registry.parameter_schema("moving_average"),
        )
        for _ in range(3)
    ]
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=8)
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
        for index, price in enumerate((100, 110, 120, 110, 100, 110, 120, 110))
    ]
    run_inputs = search_inputs(
        strategy_definitions,
        start=start,
        end=history[-1].open_time,
        content_hash=dataset_hash(history),
    )
    experiment_id: UUID | None = None

    try:
        with psycopg.connect(os.environ["DATABASE_URL"]) as candle_connection:
            candle_repository = CandleRepository(candle_connection)
            for candle in history:
                candle_repository.upsert(candle)

        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            repository = StrategyDefinitionRepository(connection)
            for definition in strategy_definitions:
                await repository.add(definition)

            queue = PostgresJobQueue(connection)
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=run_inputs,
                limits={"max_candidates": 3},
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            orchestrator = SearchOrchestrator(connection, registry)
            step = await queue.claim_next("first-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None and step.job_class == "search_step"
            assert await orchestrator.handle_step(
                step, worker_id="first-worker", now=CONTROLLED_NOW
            )
            candidate = await queue.claim_next("first-worker", now=CONTROLLED_NOW, run_id=run_id)
            assert candidate is not None and candidate.candidate_index == 0
            assert await orchestrator.handle_candidate(
                candidate, worker_id="first-worker", now=CONTROLLED_NOW + timedelta(seconds=1)
            )

            cursor = await connection.execute(
                "SELECT payload -> 'outcome' ->> 'experiment_id' FROM jobs WHERE id = %s",
                (candidate.id,),
            )
            outcome = await cursor.fetchone()
            assert outcome is not None and outcome[0] is not None
            experiment_id = UUID(outcome[0])
            snapshot_before = await ExperimentRepository(connection).get(experiment_id)
            assert snapshot_before[0].seed == 17
            assert snapshot_before[0].dataset_hash == dataset_hash(history)
            assert snapshot_before[0].engine_version == ENGINE_VERSION
            assert snapshot_before[0].code_revision == source_revision()
            assert len(snapshot_before[0].parameters["children"]) >= 2
            assert snapshot_before[1].trade_count == len(snapshot_before[2])
            assert (
                await queue.request_pause(run_id, now=CONTROLLED_NOW + timedelta(seconds=2))
                == "paused"
            )

        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as reopened:
            snapshot_after_reconnect = await ExperimentRepository(reopened).get(experiment_id)
            assert snapshot_after_reconnect == snapshot_before

            stored_inputs, stored_metrics, stored_trades = snapshot_after_reconnect
            children = stored_inputs.parameters["children"]
            resolver = StrategyDefinitionResolver(StrategyDefinitionRepository(reopened), registry)
            strategies = tuple(
                [
                    await resolver.resolve(UUID(str(member["strategy_id"])), int(member["version"]))
                    for member in children
                ]
            )
            replay = simulate(
                history,
                CompositeStrategy(strategies, MajorityPolicy()),
                initial_equity=stored_inputs.initial_equity,
                fees_bps=stored_inputs.fees_bps,
                slippage_bps=stored_inputs.slippage_bps,
            )
            replay_metrics = evaluate(replay, timeframe=stored_inputs.timeframe)
            assert [
                (trade.side, trade.entry_time, trade.exit_time, trade.exit_reason)
                for trade in replay.trades
            ] == [
                (trade.side, trade.entry_time, trade.exit_time, trade.exit_reason)
                for trade in stored_trades
            ]
            for replay_trade, stored_trade in zip(replay.trades, stored_trades, strict=True):
                assert (
                    replay_trade.entry_price,
                    replay_trade.exit_price,
                    replay_trade.quantity,
                    replay_trade.pnl,
                    replay_trade.fees,
                ) == pytest.approx(
                    (
                        stored_trade.entry_price,
                        stored_trade.exit_price,
                        stored_trade.quantity,
                        stored_trade.pnl,
                        stored_trade.fees,
                    ),
                    rel=1e-12,
                    abs=1e-12,
                )
            assert replay_metrics.trade_count == stored_metrics.trade_count
            for metric_name in (
                "total_return",
                "net_pnl",
                "win_rate",
                "max_drawdown",
                "profit_factor",
                "sharpe_ratio",
            ):
                replay_metric = getattr(replay_metrics, metric_name)
                stored_metric = getattr(stored_metrics, metric_name)
                if stored_metric is None:
                    assert replay_metric is None
                else:
                    assert replay_metric == pytest.approx(stored_metric, rel=1e-12, abs=1e-12)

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
                changed_history = CandleRepository(candle_connection).history(
                    "BTCUSDT", "1m", start, history[-1].open_time
                )
            assert dataset_hash(changed_history) != stored_inputs.dataset_hash

            queue = PostgresJobQueue(reopened)
            assert (
                await queue.resume(run_id, now=CONTROLLED_NOW + timedelta(seconds=3)) == "running"
            )
            step = await queue.claim_next(
                "resumed-worker", now=CONTROLLED_NOW + timedelta(seconds=3), run_id=run_id
            )
            assert step is not None and step.job_class == "search_step"
            orchestrator = SearchOrchestrator(reopened, registry)
            assert await orchestrator.handle_step(
                step, worker_id="resumed-worker", now=CONTROLLED_NOW + timedelta(seconds=3)
            )
            changed_candidate = await queue.claim_next(
                "resumed-worker", now=CONTROLLED_NOW + timedelta(seconds=3), run_id=run_id
            )
            assert changed_candidate is not None and changed_candidate.candidate_index == 1
            assert await orchestrator.handle_candidate(
                changed_candidate,
                worker_id="resumed-worker",
                now=CONTROLLED_NOW + timedelta(seconds=4),
            )

            run = await queue.get_run(run_id)
            cursor = await reopened.execute(
                "SELECT state, last_error FROM jobs WHERE id = %s", (changed_candidate.id,)
            )
            job = await cursor.fetchone()
            cursor = await reopened.execute(
                "SELECT count(*) FROM experiments WHERE dataset_hash = %s",
                (stored_inputs.dataset_hash,),
            )
            assert run["state"] == "failed"
            assert run["stop_reason"] == "dataset_changed"
            assert job == ("failed", "dataset_changed")
            assert (await cursor.fetchone())[0] == 1
            assert await ExperimentRepository(reopened).get(experiment_id) == snapshot_before
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await cleanup.execute("DELETE FROM result_outbox WHERE run_id = %s", (run_id,))
            await cleanup.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
            if experiment_id is not None:
                await cleanup.execute(
                    "DELETE FROM leaderboard_entries WHERE experiment_id = %s", (experiment_id,)
                )
                await cleanup.execute(
                    "DELETE FROM trades WHERE experiment_id = %s", (experiment_id,)
                )
                await cleanup.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))
            await cleanup.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time >= %s AND open_time <= %s",
                (start, history[-1].open_time),
            )


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["success", "failure", "timeout"])
async def test_reclaimed_candidate_cannot_commit_twice(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    outcome: str,
) -> None:
    run_id = uuid4()
    registry = create_default_registry()
    strategy_definitions = [
        StrategyDefinition.create(
            "moving_average",
            f"search recovery {uuid4()}",
            {"fast_window": 1, "slow_window": 2},
            registry.parameter_schema("moving_average"),
        )
        for _ in range(2)
    ]
    start = datetime(2020, 2, 3, tzinfo=UTC)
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
        for index, price in enumerate((100, 110, 120, 110, 100, 110, 120, 110))
    ]
    end = history[-1].open_time
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as revision_connection:
        previous = await revision_connection.execute(
            """
            SELECT source_revision FROM context_revisions
            WHERE symbol = 'BTCUSDT' AND timeframe = '1m'
              AND dataset_start = %s AND dataset_end = %s
            """,
            (start, end),
        )
        baseline_row = await previous.fetchone()
        baseline_revision = baseline_row[0] if baseline_row else 0
    from lab.strategy.composite import CompositeStrategy
    from lab.strategy.domain import Signal, StrategyContext

    started = Event()
    release = Event()
    health_time = [monotonic()]
    if outcome == "timeout":
        monkeypatch.setattr("lab.worker_health.monotonic", lambda: health_time[0])
    if outcome != "success":
        analyze = CompositeStrategy.analyze

        def observed_candidate(self: CompositeStrategy, context: StrategyContext) -> Signal:
            if outcome == "failure":
                raise ArithmeticError("invalid strategy arithmetic")
            started.set()
            if not release.wait(timeout=10):
                raise AssertionError("test did not release the candidate")
            return analyze(self, context)

        monkeypatch.setattr(CompositeStrategy, "analyze", observed_candidate)
    with psycopg.connect(os.environ["DATABASE_URL"]) as candles:
        for candle in history:
            CandleRepository(candles).upsert(candle)
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            repository = StrategyDefinitionRepository(connection)
            for definition in strategy_definitions:
                await repository.add(definition)
            queue = PostgresJobQueue(connection)
            health = WorkerHealth(initialized=True) if outcome == "timeout" else None
            orchestrator = SearchOrchestrator(connection, registry, health=health)
            limits = {"max_candidates": 3}
            if outcome == "timeout":
                limits["max_duration_seconds"] = 36
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(
                    strategy_definitions, start=start, end=end, content_hash=dataset_hash(history)
                ),
                limits=limits,
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("original", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            assert await orchestrator.handle_step(step, worker_id="original", now=CONTROLLED_NOW)
            stale = await queue.claim_next("original", now=CONTROLLED_NOW, run_id=run_id)
            assert stale is not None
            lost_at = CONTROLLED_NOW + timedelta(seconds=30)
            assert await queue.claim_next("replacement", now=lost_at, run_id=run_id) is None
            recovered_at = lost_at + timedelta(seconds=5)
            recovered = await queue.claim_next("replacement", now=recovered_at, run_id=run_id)
            assert recovered is not None and recovered.id == stale.id
            assert not await orchestrator.handle_candidate(
                stale, worker_id="original", now=recovered_at
            )
            assert (await queue.get_run(run_id))["tested"] == 0

            if outcome == "timeout":
                worker = asyncio.create_task(
                    orchestrator.handle_candidate(
                        recovered, worker_id="replacement", now=recovered_at
                    )
                )
                try:
                    assert await asyncio.to_thread(started.wait, 5)
                    async with await AsyncConnection.connect(
                        os.environ["DATABASE_URL"], autocommit=True
                    ) as observer:
                        observer_queue = PostgresJobQueue(observer)
                        async with asyncio.timeout(8):
                            while (run := await observer_queue.get_run(run_id))[
                                "state"
                            ] != "completed":
                                await asyncio.sleep(0.01)
                    assert run["stop_reason"] == "max_duration"
                    assert run["tested"] == 0
                    assert health is not None
                    assert not worker.done()
                    health_time[0] += 21
                    health.database_succeeded()
                    assert health.ready(), "pending CPU cleanup must not appear as stalled dispatch"
                finally:
                    release.set()
                    assert await worker
                cursor = await connection.execute(
                    "SELECT count(*) FROM experiments WHERE dataset_hash = %s",
                    (dataset_hash(history),),
                )
                assert (await cursor.fetchone())[0] == 0
                return

            with caplog.at_level(logging.INFO, logger="lab.search.orchestration"):
                assert await orchestrator.handle_candidate(
                    recovered, worker_id="replacement", now=recovered_at
                )
            run = await queue.get_run(run_id)
            assert run["tested"] == 1
            assert run["next_candidate_index"] == 1
            assert run["failure_count"] == int(outcome == "failure")
            committed = await connection.execute(
                "SELECT candidate_index, source_revision FROM result_outbox WHERE run_id = %s",
                (run_id,),
            )
            assert await committed.fetchall() == (
                [] if outcome == "failure" else [(0, baseline_revision + 1)]
            )
            cursor = await connection.execute(
                "SELECT payload->'outcome' FROM jobs WHERE id = %s", (recovered.id,)
            )
            result = (await cursor.fetchone())[0]
            if outcome == "failure":
                assert result["experiment_id"] is None
                assert "invalid strategy arithmetic" in result["failure"]
            else:
                experiment_id = UUID(result["experiment_id"])
                completion = next(
                    record
                    for record in caplog.records
                    if record.name == "lab.search.orchestration"
                    and record.getMessage() == "candidate_experiment_completed"
                )
                assert completion.job_id == str(recovered.id)
                assert completion.experiment_id == str(experiment_id)
                assert completion.worker_id == "replacement"
                assert completion.job_class == "candidate_evaluation"
                assert completion.run_id == str(run_id)
                inputs, _, _ = await ExperimentRepository(connection).get(experiment_id)
                assert inputs.seed == 17
                assert inputs.dataset_hash == dataset_hash(history)
                assert inputs.engine_version == ENGINE_VERSION
                assert inputs.code_revision == source_revision()
                assert inputs.parameters["children"] == tuple(recovered.payload["members"])
                entries = await LeaderboardRepository(connection).entries(
                    "BTCUSDT", "1m", start, end
                )
                assert [entry.experiment_id for entry in entries] == [experiment_id]
            cursor = await connection.execute(
                """
                SELECT count(*) FROM jobs
                WHERE run_id = %s AND job_class = 'search_step' AND state = 'queued'
                """,
                (run_id,),
            )
            assert (await cursor.fetchone())[0] == 1
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await cleanup.execute("DELETE FROM result_outbox WHERE run_id = %s", (run_id,))
            await cleanup.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
            await cleanup.execute(
                "DELETE FROM leaderboard_entries WHERE dataset_start = %s", (start,)
            )
            await cleanup.execute(
                "DELETE FROM trades WHERE experiment_id IN "
                "(SELECT id FROM experiments WHERE dataset_start = %s)",
                (start,),
            )
            await cleanup.execute("DELETE FROM experiments WHERE dataset_start = %s", (start,))
            await cleanup.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time BETWEEN %s AND %s",
                (start, end),
            )


@pytest.mark.asyncio
async def test_duration_preserves_active_time_across_pause_and_resume() -> None:
    run_id = uuid4()
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        queue = PostgresJobQueue(connection)
        registry, strategies = definitions()
        for definition in strategies:
            await StrategyDefinitionRepository(connection).add(definition)
        orchestrator = SearchOrchestrator(connection, registry)
        try:
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=search_inputs(strategies),
                limits={"max_duration_seconds": 10},
            )
            await queue.enqueue(run_id, "search_step", {}, run_after=CONTROLLED_NOW)
            step = await queue.claim_next("clock", now=CONTROLLED_NOW, run_id=run_id)
            assert step is not None
            assert await orchestrator.handle_step(step, worker_id="clock", now=CONTROLLED_NOW)

            paused_at = CONTROLLED_NOW + timedelta(seconds=4)
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as pausing:
                await pausing.execute(
                    "SELECT id FROM search_runs WHERE id = %s FOR UPDATE", (run_id,)
                )
                assert await queue.claim_next("clock", now=paused_at, run_id=run_id) is None
            assert await queue.request_pause(run_id, now=paused_at) == "paused"
            resumed_at = paused_at + timedelta(hours=1)
            assert await queue.resume(run_id, now=resumed_at) == "running"
            candidate = await queue.claim_next("clock", now=resumed_at, run_id=run_id)
            assert candidate is not None and candidate.job_class == "candidate_evaluation"
            assert await queue.complete_candidate(
                candidate.id,
                worker_id="clock",
                score=0,
                failure=None,
                now=resumed_at,
            )

            check_at = resumed_at + timedelta(seconds=5)
            step = await queue.claim_next("clock", now=check_at, run_id=run_id)
            assert step is not None
            assert await orchestrator.handle_step(step, worker_id="clock", now=check_at)
            assert (await queue.get_run(run_id))["state"] == "running"
            expired_at = resumed_at + timedelta(seconds=6)
            candidate = await queue.claim_next("clock", now=expired_at, run_id=run_id)
            assert candidate is not None and candidate.job_class == "candidate_evaluation"
            assert await orchestrator.handle_candidate(candidate, worker_id="clock", now=expired_at)
            run = await queue.get_run(run_id)
            assert run["state"] == "completed"
            assert run["stop_reason"] == "max_duration"
            assert run["tested"] == 1
            assert run["started_at"] == CONTROLLED_NOW
        finally:
            await delete_run(run_id)
