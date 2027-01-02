from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection

from conftest import SYNTHETIC_OWNER
from lab import worker as worker_module
from lab.api import app
from lab.backtest.engine import simulate
from lab.backtest.evaluation import evaluate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    ExperimentRepository,
    dataset_hash,
    source_revision,
)
from lab.backtest.trace import TraceUnavailableReason, trace_experiment
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.search.queue import PostgresJobQueue
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.builtins import MovingAverageStrategy
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.trace.persistence import PostgresTraceRepository, _canonical_size
from lab.trace.queue import PostgresTraceQueue, TraceBuildJob
from lab.trace.worker import _serialize_trace, execute_trace_build
from lab.worker_health import probe_worker_health


def history() -> list[Candle]:
    start = datetime(2030, 1, 1, tzinfo=UTC)
    return [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(str(price)),
            Decimal(str(price + 1)),
            Decimal(str(price - 1)),
            Decimal(str(price)),
            Decimal("2"),
            True,
        )
        for index, price in enumerate((100, 110, 120, 90, 80))
    ]


async def create_experiment(*, owner_id: str = SYNTHETIC_OWNER) -> tuple[UUID, list[Candle]]:
    candles = history()
    registry = create_default_registry()
    definition = StrategyDefinition(
        uuid4(),
        1,
        "moving_average",
        f"Trace API {uuid4()}",
        "trend",
        {"fast_window": 1, "slow_window": 2},
        registry.parameter_schema("moving_average"),
    )
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        for candle in candles:
            repository.upsert(candle)

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection, owner_id=owner_id).add(definition)
        inputs = ExperimentInput(
            symbol="BTCUSDT",
            timeframe="1m",
            dataset_start=candles[0].open_time,
            dataset_end=candles[-1].open_time,
            dataset_hash=dataset_hash(candles),
            strategy_definition_id=definition.strategy_id,
            strategy_version=definition.version,
            parameters=definition.parameters,
            initial_equity=1000,
            fees_bps=0,
            slippage_bps=0,
            seed=17,
            engine_version=ENGINE_VERSION,
            code_revision=source_revision(),
        )
        result = simulate(
            candles,
            MovingAverageStrategy(1, 2),
            initial_equity=inputs.initial_equity,
            fees_bps=inputs.fees_bps,
            slippage_bps=inputs.slippage_bps,
        )
        experiment_id = await ExperimentRepository(connection).add(
            inputs,
            result,
            evaluate(result, timeframe=inputs.timeframe),
            owner_id=owner_id,
        )
    return experiment_id, candles


async def clean_experiment(connection: AsyncConnection, experiment_id: UUID) -> None:
    cursor = await connection.execute("SELECT to_regclass('public.trace_jobs')")
    if (await cursor.fetchone())[0] is not None:
        cursor = await connection.execute(
            "SELECT id, reservation_bytes, record_reserved, retained_bytes "
            "FROM trace_jobs WHERE experiment_id = %s FOR UPDATE",
            (experiment_id,),
        )
        job = await cursor.fetchone()
        if job is not None:
            cursor = await connection.execute(
                "SELECT 1 FROM trace_artifacts WHERE experiment_id = %s",
                (experiment_id,),
            )
            if await cursor.fetchone() is not None:
                return
            await connection.execute("DELETE FROM trace_staging_pages WHERE job_id = %s", (job[0],))
            await connection.execute("DELETE FROM trace_jobs WHERE id = %s", (job[0],))
            await connection.execute(
                """
                UPDATE trace_storage_budget SET
                    reserved_bytes = reserved_bytes - %s,
                    retained_bytes = retained_bytes - %s,
                    reserved_records = reserved_records - %s,
                    retained_records = retained_records - %s
                WHERE id = 1
                """,
                (job[1], job[3], int(job[2]), int(job[2] is False and job[3] > 0)),
            )
    await connection.execute("DELETE FROM trades WHERE experiment_id = %s", (experiment_id,))
    await connection.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))


@pytest.mark.asyncio
async def test_trace_get_is_read_only_and_post_coalesces_without_publishing_partial_pages() -> None:
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as maintenance:
        async with maintenance.transaction():
            await maintenance.execute("SELECT id FROM queue_dispatch_state WHERE id = 1 FOR UPDATE")
            experiment_id, candles = await create_experiment()
            other_experiment_id, _ = await create_experiment()
            try:
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    path = f"/api/experiments/{experiment_id}/trace"
                    before = await client.get(path)
                    assert before.status_code == 200, before.text
                    before_body = before.json()
                    assert before_body["status"] == "not_requested"
                    assert before_body["inputs"]["symbol"] == "BTCUSDT"
                    assert before_body["inputs"]["timeframe"] == "1m"
                    assert before_body["inputs"]["seed"] == 17
                    not_requested_page = await client.get(f"{path}/pages/0")
                    assert not_requested_page.status_code == 409, not_requested_page.text
                    assert not_requested_page.json()["status"] == "not_requested"
                    assert (await client.get(f"{path}/pages/-1")).status_code == 422
                    missing = await client.get(f"/api/experiments/{uuid4()}/trace")
                    assert missing.status_code == 404

                    cursor = await maintenance.execute(
                        "SELECT count(*) FROM trace_jobs WHERE experiment_id = %s",
                        (experiment_id,),
                    )
                    assert (await cursor.fetchone())[0] == 0

                    first = await client.post(path)
                    assert first.status_code == 202, first.text
                    first_body = first.json()
                    assert first_body["status"] == "pending"
                    assert first_body["status_url"] == path

                    busy = await client.post(f"/api/experiments/{other_experiment_id}/trace")
                    assert busy.status_code == 503, busy.text
                    assert busy.json()["detail"]["code"] == "trace_slot_busy"
                    second = await client.post(path)
                    assert second.status_code == 202, second.text
                    assert second.json()["job_id"] == first_body["job_id"]

                    pending = await client.get(path)
                    assert pending.status_code == 202, pending.text
                    assert pending.json()["status"] == "pending"

                    page = await client.get(f"{path}/pages/0")
                    assert page.status_code == 202, page.text
                    assert page.json()["status"] == "pending"
                    assert "candles" not in page.json()
                    assert "points" not in page.json()

                    cursor = await maintenance.execute(
                        "SELECT count(*) FROM trace_jobs WHERE experiment_id = %s",
                        (experiment_id,),
                    )
                    assert (await cursor.fetchone())[0] == 1
                    assert len(candles) == 5
            finally:
                await clean_experiment(maintenance, experiment_id)
                await clean_experiment(maintenance, other_experiment_id)


@pytest.mark.asyncio
async def test_concurrent_trace_requests_from_independent_connections_reserve_one_slot() -> None:
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as maintenance:
        async with maintenance.transaction():
            experiment_ids = [await create_experiment() for _ in range(2)]
            ids = [result[0] for result in experiment_ids]
            try:
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    responses = await asyncio.gather(
                        *(
                            client.post(f"/api/experiments/{experiment_id}/trace")
                            for experiment_id in ids
                        )
                    )
                assert sorted(response.status_code for response in responses) == [202, 503]
                unavailable = next(
                    response for response in responses if response.status_code == 503
                )
                assert unavailable.json()["detail"]["code"] == "trace_slot_busy"

                cursor = await maintenance.execute(
                    "SELECT count(*) FROM trace_jobs WHERE state IN ('queued', 'running')"
                )
                assert (await cursor.fetchone())[0] == 1
                cursor = await maintenance.execute(
                    "SELECT reserved_bytes, reserved_records FROM trace_storage_budget WHERE id = 1"
                )
                assert await cursor.fetchone() == (16 * 1024 * 1024, 1)
            finally:
                for experiment_id in ids:
                    await clean_experiment(maintenance, experiment_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", ["bytes", "records"])
async def test_trace_request_fails_before_enqueue_when_retention_budget_is_full(limit: str) -> None:
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as maintenance:
        async with maintenance.transaction():
            experiment_id, _ = await create_experiment()
            cursor = await maintenance.execute(
                "SELECT retained_bytes, retained_records FROM trace_storage_budget WHERE id = 1"
            )
            old_bytes, old_records = await cursor.fetchone()
            try:
                async with await AsyncConnection.connect(
                    os.environ["MIGRATION_DATABASE_URL"]
                ) as mutation:
                    if limit == "bytes":
                        await mutation.execute(
                            "UPDATE trace_storage_budget SET retained_bytes = %s WHERE id = 1",
                            (256 * 1024 * 1024 - 16 * 1024 * 1024 + 1,),
                        )
                    else:
                        await mutation.execute(
                            "UPDATE trace_storage_budget SET retained_records = 256 WHERE id = 1"
                        )

                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    response = await client.post(f"/api/experiments/{experiment_id}/trace")
                assert response.status_code == 503
                assert response.json()["detail"]["code"] == "trace_storage_full"
                cursor = await maintenance.execute(
                    "SELECT count(*) FROM trace_jobs WHERE experiment_id = %s", (experiment_id,)
                )
                assert (await cursor.fetchone())[0] == 0
            finally:
                async with await AsyncConnection.connect(
                    os.environ["MIGRATION_DATABASE_URL"]
                ) as mutation:
                    await mutation.execute(
                        "UPDATE trace_storage_budget SET retained_bytes = %s, "
                        "retained_records = %s WHERE id = 1",
                        (old_bytes, old_records),
                    )
                await clean_experiment(maintenance, experiment_id)


@pytest.mark.asyncio
async def test_trace_limit_status_accounts_for_its_full_retained_payload() -> None:
    experiment_id, candles = await create_experiment()
    oversized_end = candles[0].open_time + timedelta(minutes=25_920)
    try:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as mutation:
            await mutation.execute(
                "UPDATE experiments SET dataset_end = %s WHERE id = %s",
                (oversized_end, experiment_id),
            )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(f"/api/experiments/{experiment_id}/trace")

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["status"] == "unavailable"
        assert payload["reason"] == "trace_limit_exceeded"
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            cursor = await connection.execute(
                "SELECT retained_bytes, reservation_bytes, record_reserved "
                "FROM trace_jobs WHERE experiment_id = %s",
                (experiment_id,),
            )
            assert await cursor.fetchone() == (_canonical_size(payload), 0, False)
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_trace_child_failure_emits_correlated_json_without_job_payload(
    capfd: pytest.CaptureFixture[str],
) -> None:
    job_id = uuid4()
    experiment_id = uuid4()
    job = TraceBuildJob(
        id=job_id,
        experiment_id=experiment_id,
        generation=1,
        attempts=1,
        fencing_token=1,
        lock_owner="trace-log-worker",
        lease_expires_at=datetime.now(UTC) + timedelta(minutes=1),
    )

    outcome, _result, _deadline = await execute_trace_build(
        cast(str, 1),
        job,
        worker_id="trace-log-worker",
        stop=asyncio.Event(),
        lease_lost=asyncio.Event(),
    )

    captured = capfd.readouterr()
    events = [json.loads(line) for line in captured.out.splitlines() if line.startswith("{")]
    assert outcome == "transient"
    assert len(events) == 1
    event = events[0]
    assert event["logger"] == "lab.trace.worker"
    assert event["message"] == "trace_child_failed"
    assert event["job_id"] == str(job_id)
    assert event["experiment_id"] == str(experiment_id)
    assert event["worker_id"] == "trace-log-worker"
    assert event["job_class"] == "trace_build"
    assert "run_id" not in event
    assert "payload" not in event
    assert "credential" not in captured.out
    assert "postgresql://" not in captured.out


@pytest.mark.asyncio
async def test_post_after_terminal_failure_reuses_row_and_advances_generation() -> None:
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as maintenance:
        async with maintenance.transaction():
            experiment_id, _ = await create_experiment()
            try:
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    first = await client.post(f"/api/experiments/{experiment_id}/trace")
                    assert first.status_code == 202, first.text
                    job_id = first.json()["job_id"]

                    async with await AsyncConnection.connect(
                        os.environ["MIGRATION_DATABASE_URL"]
                    ) as mutation:
                        await mutation.execute(
                            """
                            UPDATE trace_jobs SET state = 'failed', result_status = 'failed',
                                reservation_bytes = 0, retained_bytes = 24,
                                record_reserved = false, failure_code = 'trace_failed',
                                completed_at = now()
                            WHERE id = %s
                            """,
                            (UUID(job_id),),
                        )
                        await mutation.execute(
                            """
                            UPDATE trace_storage_budget SET reserved_bytes = 0,
                                retained_bytes = retained_bytes + 24,
                                reserved_records = 0, retained_records = 1
                            WHERE id = 1
                            """
                        )

                    failed = await client.get(f"/api/experiments/{experiment_id}/trace")
                    assert failed.status_code == 200
                    assert failed.json()["status"] == "failed"
                    retry = await client.post(f"/api/experiments/{experiment_id}/trace")
                    assert retry.status_code == 202, retry.text
                    assert retry.json()["job_id"] == job_id

                    cursor = await maintenance.execute(
                        "SELECT generation, state, reservation_bytes, retained_bytes, "
                        "record_reserved FROM trace_jobs WHERE id = %s",
                        (UUID(job_id),),
                    )
                    assert await cursor.fetchone() == (2, "queued", 16 * 1024 * 1024, 24, False)
            finally:
                await clean_experiment(maintenance, experiment_id)


@pytest.mark.asyncio
async def test_shared_dispatcher_cycles_through_trace_and_search_classes() -> None:
    experiment_id, _ = await create_experiment()
    run_id = uuid4()
    trace_job_id = uuid4()
    try:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as first:
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as second:
                queue = PostgresJobQueue(first)
                await queue.create_run(run_id=run_id, seed=17, inputs={}, limits={})
                await first.execute(
                    "UPDATE search_runs SET state = 'running' WHERE id = %s", (run_id,)
                )
                await queue.enqueue(run_id, "search_step", {}, run_after=datetime.now(UTC))
                await queue.enqueue(
                    run_id,
                    "candidate_evaluation",
                    {},
                    candidate_index=0,
                    run_after=datetime.now(UTC),
                )
                await first.execute(
                    """
                    INSERT INTO trace_jobs (id, experiment_id, state, run_after)
                    VALUES (%s, %s, 'queued', %s)
                    """,
                    (trace_job_id, experiment_id, datetime.now(UTC)),
                )
                await first.execute(
                    "UPDATE queue_dispatch_state SET last_job_class = 'candidate_evaluation' "
                    "WHERE id = 1"
                )
                await first.commit()

                first_claim = await queue.claim_next("fair-trace-a")
                second_claim = await PostgresJobQueue(second).claim_next("fair-trace-b")
                third_claim = await queue.claim_next("fair-trace-a")

                assert first_claim is not None and first_claim.job_class == "trace_build"
                assert second_claim is not None and second_claim.job_class == "search_step"
                assert third_claim is not None and third_claim.job_class == "candidate_evaluation"
                await queue.acknowledge(second_claim.id, worker_id="fair-trace-b")
                await queue.acknowledge(third_claim.id, worker_id="fair-trace-a")
                await first.execute(
                    """
                    UPDATE trace_jobs SET state = 'failed', result_status = 'failed',
                        failure_code = 'test_cleanup', completed_at = now(),
                        lock_owner = NULL, lease_expires_at = NULL
                    WHERE id = %s
                    """,
                    (trace_job_id,),
                )
                await first.commit()
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await cleanup.execute("DELETE FROM trace_jobs WHERE id = %s", (trace_job_id,))
            await clean_experiment(cleanup, experiment_id)
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await cleanup.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


@pytest.mark.asyncio
async def test_search_pause_resume_and_progress_are_isolated_from_trace_completion() -> None:
    experiment_id, _ = await create_experiment()
    run_id = uuid4()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text

        now = datetime.now(UTC) + timedelta(seconds=1)
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            search_queue = PostgresJobQueue(connection)
            await search_queue.create_run(run_id=run_id, seed=17, inputs={}, limits={})
            await connection.execute(
                """
                UPDATE search_runs SET state = 'running', started_at = %s,
                    active_since = %s, tested = 7, failure_count = 2,
                    next_candidate_index = 12
                WHERE id = %s
                """,
                (now, now, run_id),
            )
            await connection.execute(
                "UPDATE queue_dispatch_state SET last_job_class = 'candidate_evaluation' "
                "WHERE id = 1"
            )
            await search_queue.enqueue(run_id, "search_step", {}, run_after=now)
            trace_job = await search_queue.claim_next("isolated-trace-worker", now=now)
            assert trace_job is not None and trace_job.job_class == "trace_build"

            assert await search_queue.request_pause(run_id, now=now) == "paused"
            paused_trace = await connection.execute(
                "SELECT state, lock_owner FROM trace_jobs WHERE id = %s", (trace_job.id,)
            )
            assert await paused_trace.fetchone() == ("running", "isolated-trace-worker")

            assert await search_queue.resume(run_id, now=now + timedelta(seconds=5)) == "running"
            assert await PostgresTraceQueue(connection).complete_unavailable(
                trace_job,
                worker_id="isolated-trace-worker",
                reason=TraceUnavailableReason.INCOMPLETE_HISTORY,
                now=now + timedelta(seconds=6),
            )

            run = await search_queue.get_run(run_id)
            assert run["state"] == "running"
            assert (run["tested"], run["failure_count"], run["next_candidate_index"]) == (7, 2, 12)
            trace_state = await connection.execute(
                "SELECT state, result_status FROM trace_jobs WHERE id = %s", (trace_job.id,)
            )
            assert await trace_state.fetchone() == ("succeeded", "unavailable")
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)
            await cleanup.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


@pytest.mark.asyncio
async def test_trace_claim_renews_only_the_current_fenced_owner() -> None:
    experiment_id, _ = await create_experiment()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text

        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            job = await PostgresJobQueue(connection).claim_next("trace-owner")
            assert job is not None and job.job_class == "trace_build"
            trace_queue = PostgresTraceQueue(connection)
            assert await trace_queue.renew(job, worker_id="trace-owner")
            assert await trace_queue.owns_lease(job, worker_id="trace-owner")
            assert not await trace_queue.renew(job, worker_id="stale-owner")

            stale = replace(job, fencing_token=job.fencing_token - 1)
            assert not await trace_queue.renew(stale, worker_id="trace-owner")

            expired_at = job.lease_expires_at + timedelta(seconds=31)
            assert not await trace_queue.renew(job, worker_id="trace-owner", now=expired_at)
            assert not await trace_queue.owns_lease(job, worker_id="trace-owner", now=expired_at)
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await cleanup.execute(
                "UPDATE trace_jobs SET state = 'failed', result_status = 'failed', "
                "failure_code = 'test_cleanup', lock_owner = NULL, lease_expires_at = NULL, "
                "reservation_bytes = 0, record_reserved = false, completed_at = now() "
                "WHERE experiment_id = %s",
                (experiment_id,),
            )
            await cleanup.execute(
                "UPDATE trace_storage_budget SET reserved_bytes = 0, reserved_records = 0 "
                "WHERE id = 1"
            )
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reason",
    [
        TraceUnavailableReason.INCOMPLETE_HISTORY,
        TraceUnavailableReason.DATASET_MISMATCH,
        TraceUnavailableReason.ENGINE_PROVENANCE_MISMATCH,
        TraceUnavailableReason.STRATEGY_IDENTITY_MISMATCH,
        TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE,
    ],
)
async def test_worker_unavailable_reasons_are_terminal_and_expose_no_pages(
    reason: TraceUnavailableReason,
) -> None:
    experiment_id, _ = await create_experiment()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text

            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                dispatcher = PostgresJobQueue(connection)
                job = await dispatcher.claim_next("unavailable-worker")
                assert job is not None and job.job_class == "trace_build"
                assert await PostgresTraceQueue(connection).complete_unavailable(
                    job,
                    worker_id="unavailable-worker",
                    reason=reason,
                )

            status = await client.get(f"/api/experiments/{experiment_id}/trace")
            assert status.status_code == 200
            assert status.json()["status"] == "unavailable"
            assert status.json()["reason"] == reason.value
            assert status.json()["inputs"]["seed"] == 17
            assert "candles" not in status.json()
            assert "points" not in status.json()

            page = await client.get(f"/api/experiments/{experiment_id}/trace/pages/0")
            assert page.status_code == 200
            assert page.json()["status"] == "unavailable"
            assert page.json()["reason"] == reason.value
            assert "candles" not in page.json()
            assert "points" not in page.json()

            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                cursor = await connection.execute(
                    "SELECT state, attempts, generation FROM trace_jobs WHERE experiment_id = %s",
                    (experiment_id,),
                )
                assert await cursor.fetchone() == ("succeeded", 1, 1)
                cursor = await connection.execute(
                    "SELECT count(*) FROM trace_artifacts WHERE experiment_id = %s",
                    (experiment_id,),
                )
                assert (await cursor.fetchone())[0] == 0

            retry = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert retry.status_code == 202
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                cursor = await connection.execute(
                    "SELECT generation, attempts, state FROM trace_jobs WHERE experiment_id = %s",
                    (experiment_id,),
                )
                assert await cursor.fetchone() == (2, 0, "queued")
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_trace_expired_lease_requeues_with_a_new_fencing_token() -> None:
    experiment_id, _ = await create_experiment()
    dispatch_at = datetime(2030, 1, 1, tzinfo=UTC)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text

        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            queue = PostgresJobQueue(connection)
            expired = await queue.claim_next("expired-worker", now=dispatch_at)
            assert expired is not None and expired.job_class == "trace_build"
            reclaimed_at = expired.lease_expires_at + timedelta(seconds=1)
            assert await queue.claim_next("reclaimer", now=reclaimed_at) is None
            replacement = await queue.claim_next(
                "replacement-worker", now=reclaimed_at + timedelta(seconds=5)
            )
            assert replacement is not None and replacement.job_class == "trace_build"
            assert replacement.attempts == 2
            assert replacement.fencing_token > expired.fencing_token
            assert not await PostgresTraceQueue(connection).renew(
                expired, worker_id="expired-worker", now=reclaimed_at + timedelta(seconds=5)
            )
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_stale_attempt_pages_are_hidden_and_cannot_publish_after_reclaim() -> None:
    experiment_id, candles = await create_experiment()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text

            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                dispatcher = PostgresJobQueue(connection)
                stale_job = await dispatcher.claim_next("stale-worker")
                assert stale_job is not None and stale_job.job_class == "trace_build"
                repository = PostgresTraceRepository(connection, owner_id=SYNTHETIC_OWNER)
                inputs = await repository._get_inputs(experiment_id)
                phases: list[str] = []
                historical = await trace_experiment(
                    inputs,
                    candles,
                    StrategyDefinitionRepository(connection, owner_id=SYNTHETIC_OWNER),
                    create_default_registry(),
                    on_phase=phases.append,
                )
                assert phases == ["database", "compute"]
                pages, manifest = _serialize_trace(experiment_id, inputs, candles, historical)
                page = pages[0]
                trace_queue = PostgresTraceQueue(connection)
                await trace_queue.stage_page(
                    stale_job,
                    worker_id="stale-worker",
                    page_index=page["page_index"],
                    page_count=len(pages),
                    symbol=inputs.symbol,
                    timeframe=inputs.timeframe,
                    dataset_start=inputs.dataset_start,
                    dataset_end=inputs.dataset_end,
                    dataset_hash=inputs.dataset_hash,
                    candles=page["candles"],
                    points=page["points"],
                    candle_payload_bytes=page["candle_payload_bytes"],
                    point_payload_bytes=page["point_payload_bytes"],
                )

            hidden = await client.get(f"/api/experiments/{experiment_id}/trace/pages/0")
            assert hidden.status_code == 202
            assert "candles" not in hidden.json()
            assert "points" not in hidden.json()

            reclaimed_at = datetime.now(UTC) + timedelta(seconds=1)
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                await connection.execute(
                    "UPDATE trace_jobs SET lease_expires_at = %s WHERE id = %s",
                    (reclaimed_at - timedelta(seconds=1), stale_job.id),
                )
                dispatcher = PostgresJobQueue(connection)
                assert await dispatcher.claim_next("reclaimer", now=reclaimed_at) is None
                replacement = await dispatcher.claim_next(
                    "replacement-worker", now=reclaimed_at + timedelta(seconds=6)
                )
                assert replacement is not None and replacement.job_class == "trace_build"
                assert replacement.fencing_token > stale_job.fencing_token
                assert not await PostgresTraceQueue(connection).publish(
                    stale_job,
                    worker_id="stale-worker",
                    manifest=manifest,
                    deadline_at=reclaimed_at + timedelta(minutes=1),
                    now=reclaimed_at + timedelta(seconds=7),
                )
                cursor = await connection.execute(
                    "SELECT count(*) FROM trace_artifacts WHERE experiment_id = %s",
                    (experiment_id,),
                )
                assert (await cursor.fetchone())[0] == 0
                cursor = await connection.execute(
                    "SELECT count(*) FROM trace_staging_pages WHERE job_id = %s",
                    (stale_job.id,),
                )
                assert (await cursor.fetchone())[0] == 0
            still_pending = await client.get(f"/api/experiments/{experiment_id}/trace/pages/0")
            assert still_pending.status_code == 202
            assert "candles" not in still_pending.json()
            assert "points" not in still_pending.json()
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_trace_transient_failures_back_off_then_release_the_reserved_slot() -> None:
    experiment_id, _ = await create_experiment()
    dispatch_at = datetime(2030, 1, 1, tzinfo=UTC)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        cursor = await connection.execute(
            "SELECT retained_bytes, retained_records FROM trace_storage_budget WHERE id = 1"
        )
        baseline_retained_bytes, baseline_retained_records = await cursor.fetchone()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202

        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            queue = PostgresJobQueue(connection)
            trace_queue = PostgresTraceQueue(connection)
            first = await queue.claim_next("retry-worker", now=dispatch_at)
            assert first is not None and first.job_class == "trace_build"
            assert (
                await trace_queue.retry(
                    first,
                    worker_id="stale-worker",
                    error="stale owner",
                    now=dispatch_at + timedelta(seconds=1),
                )
                is None
            )
            assert (
                await trace_queue.retry(
                    first,
                    worker_id="retry-worker",
                    error="transient database failure",
                    now=dispatch_at + timedelta(seconds=1),
                )
                == "queued"
            )
            assert (
                await queue.claim_next("retry-worker", now=dispatch_at + timedelta(seconds=5))
                is None
            )
            cursor = await connection.execute(
                "SELECT reserved_bytes, reserved_records FROM trace_storage_budget WHERE id = 1"
            )
            assert await cursor.fetchone() == (16 * 1024 * 1024, 1)
            await connection.commit()

            second = await queue.claim_next("retry-worker", now=dispatch_at + timedelta(seconds=6))
            assert second is not None and second.job_class == "trace_build"
            assert second.attempts == 2
            assert second.fencing_token > first.fencing_token
            assert (
                await trace_queue.retry(
                    second,
                    worker_id="retry-worker",
                    error="transient database failure",
                    now=dispatch_at + timedelta(seconds=7),
                )
                == "queued"
            )
            assert (
                await queue.claim_next("retry-worker", now=dispatch_at + timedelta(seconds=36))
                is None
            )

            third = await queue.claim_next("retry-worker", now=dispatch_at + timedelta(seconds=37))
            assert third is not None and third.job_class == "trace_build"
            assert third.attempts == 3
            assert (
                await trace_queue.retry(
                    third,
                    worker_id="retry-worker",
                    error="third transient database failure",
                    now=dispatch_at + timedelta(seconds=38),
                )
                == "failed"
            )
            cursor = await connection.execute(
                "SELECT state, result_status, failure_code, reservation_bytes, retained_bytes "
                "FROM trace_jobs WHERE experiment_id = %s",
                (experiment_id,),
            )
            state, result, failure, reserved, retained = await cursor.fetchone()
            assert (state, result, failure, reserved) == ("failed", "failed", "trace_failed", 0)
            assert retained > 0
            cursor = await connection.execute(
                "SELECT reserved_bytes, retained_bytes, reserved_records, retained_records "
                "FROM trace_storage_budget WHERE id = 1"
            )
            (
                reserved_bytes,
                retained_bytes,
                reserved_records,
                retained_records,
            ) = await cursor.fetchone()
            assert (reserved_bytes, reserved_records, retained_records) == (
                0,
                0,
                baseline_retained_records + 1,
            )
            assert retained_records == baseline_retained_records + 1
            assert retained_bytes == baseline_retained_bytes + retained

            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                status = await client.get(f"/api/experiments/{experiment_id}/trace")
            assert status.status_code == 200, status.text
            assert status.json()["status"] == "failed"
            assert status.json()["error"] == "trace_failed"
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_deadline_exhaustion_is_terminal_failed_and_requires_explicit_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    experiment_id, _ = await create_experiment()

    async def deadline_result(*args: object, **kwargs: object) -> tuple[str, None, datetime]:
        return "deadline", None, datetime.now(UTC)

    monkeypatch.setattr(worker_module, "execute_trace_build", deadline_result)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                job = await PostgresJobQueue(connection).claim_next("deadline-worker")
                assert job is not None and job.job_class == "trace_build"
                await worker_module._handle_trace_job(
                    os.environ["DATABASE_URL"],
                    connection,
                    job,
                    worker_id="deadline-worker",
                    stop=asyncio.Event(),
                    lease_lost=asyncio.Event(),
                )

            status = await client.get(f"/api/experiments/{experiment_id}/trace")
            assert status.status_code == 200
            assert status.json()["status"] == "failed"
            assert status.json()["error"] == "trace_deadline_exceeded"
            assert "candles" not in status.json()
            assert "points" not in status.json()
            retry = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert retry.status_code == 202

            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                cursor = await connection.execute(
                    "SELECT generation, attempts, state FROM trace_jobs WHERE experiment_id = %s",
                    (experiment_id,),
                )
                assert await cursor.fetchone() == (2, 0, "queued")
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_publication_past_deadline_releases_the_trace_slot_as_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    experiment_id, _ = await create_experiment()

    async def late_result(
        *args: object, **kwargs: object
    ) -> tuple[str, dict[str, object], datetime]:
        return "available", {}, datetime.now(UTC) - timedelta(seconds=1)

    monkeypatch.setattr(worker_module, "execute_trace_build", late_result)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                job = await PostgresJobQueue(connection).claim_next("late-worker")
                assert job is not None and job.job_class == "trace_build"
                await worker_module._handle_trace_job(
                    os.environ["DATABASE_URL"],
                    connection,
                    job,
                    worker_id="late-worker",
                    stop=asyncio.Event(),
                    lease_lost=asyncio.Event(),
                )

            status = await client.get(f"/api/experiments/{experiment_id}/trace")
            assert status.status_code == 200
            assert status.json()["status"] == "failed"
            assert status.json()["error"] == "trace_deadline_exceeded"
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                cursor = await connection.execute(
                    "SELECT state, reservation_bytes FROM trace_jobs WHERE experiment_id = %s",
                    (experiment_id,),
                )
                assert await cursor.fetchone() == ("failed", 0)
                cursor = await connection.execute(
                    "SELECT reserved_bytes, reserved_records FROM trace_storage_budget WHERE id = 1"
                )
                assert await cursor.fetchone() == (0, 0)
    finally:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_trace_child_database_stall_fails_readiness_while_liveness_stays_up(
    tmp_path: Path,
) -> None:
    experiment_id, _candles = await create_experiment()
    worker = None
    worker_log_path = tmp_path / "trace-health-worker.log"
    try:
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as blocker:
            await blocker.execute("LOCK TABLE candles IN ACCESS EXCLUSIVE MODE")
            with worker_log_path.open("w") as worker_log:
                worker = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "lab.worker",
                    env={
                        **os.environ,
                        "DATABASE_URL": os.environ.get(
                            "SEARCH_DATABASE_URL", os.environ["DATABASE_URL"]
                        ),
                        "LAB_WORKLOAD_ROLE": "search",
                    },
                    stdout=worker_log,
                    stderr=asyncio.subprocess.STDOUT,
                )
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                requested = await client.post(f"/api/experiments/{experiment_id}/trace")
                assert requested.status_code == 202, requested.text

                async with asyncio.timeout(12):
                    while True:
                        cursor = await blocker.execute(
                            """
                            SELECT 1 FROM pg_locks
                            WHERE relation = 'candles'::regclass AND NOT granted LIMIT 1
                            """
                        )
                        if await cursor.fetchone() is not None:
                            break
                        await asyncio.sleep(0.05)

                await asyncio.sleep(21)
                assert await asyncio.to_thread(probe_worker_health, live=True)
                assert not await asyncio.to_thread(probe_worker_health), (
                    "a child blocked on PostgreSQL must not be reported ready"
                )
            await blocker.rollback()

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                try:
                    async with asyncio.timeout(15):
                        while True:
                            status = await client.get(f"/api/experiments/{experiment_id}/trace")
                            if status.status_code == 200 and status.json()["status"] == "available":
                                break
                            await asyncio.sleep(0.1)
                except TimeoutError as error:
                    raise AssertionError(worker_log_path.read_text()) from error
                assert await asyncio.to_thread(probe_worker_health)
    finally:
        if worker is not None and worker.returncode is None:
            worker.terminate()
            await asyncio.wait_for(worker.wait(), timeout=8)
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)


@pytest.mark.asyncio
async def test_worker_publishes_complete_immutable_trace_pages() -> None:
    experiment_id, candles = await create_experiment()
    worker = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "lab.worker",
        env={
            **os.environ,
            "DATABASE_URL": os.environ.get(
                "SEARCH_DATABASE_URL", os.environ["DATABASE_URL"]
            ),
            "LAB_WORKLOAD_ROLE": "search",
        },
    )
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requested = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert requested.status_code == 202, requested.text
            async with asyncio.timeout(15):
                while True:
                    status = await client.get(f"/api/experiments/{experiment_id}/trace")
                    if status.status_code == 200:
                        status_body = status.json()
                        if status_body["status"] != "pending":
                            break
                    await asyncio.sleep(0.1)

            assert status_body["status"] == "available"
            assert status_body["page_size"] == 1024
            assert status_body["page_count"] == 1
            assert status_body["point_count"] == 4
            assert status_body["dataset_hash"] == dataset_hash(candles)

            page_path = f"/api/experiments/{experiment_id}/trace/pages/0"
            first_page = await client.get(page_path)
            assert first_page.status_code == 200, first_page.text
            first_body = first_page.json()
            assert first_body["status"] == "available"
            assert first_body["page_index"] == 0
            assert len(first_body["candles"]) == 5
            assert len(first_body["points"]) == 4
            assert first_body["points"][-1]["next_open_time"] == candles[-1].open_time.isoformat()

            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                cursor = await connection.execute(
                    """
                    SELECT a.payload_bytes, a.manifest, p.payload_bytes,
                           c.payload_bytes, c.candles, j.retained_bytes,
                           b.retained_bytes,
                           (SELECT sum(retained_bytes) FROM trace_jobs),
                           (SELECT sum(payload_bytes) FROM trace_candle_pages)
                    FROM trace_artifacts AS a
                    JOIN trace_point_pages AS p ON p.artifact_id = a.id
                    JOIN trace_candle_pages AS c
                      ON c.symbol = a.symbol AND c.timeframe = a.timeframe
                     AND c.dataset_start = a.dataset_start AND c.dataset_end = a.dataset_end
                     AND c.dataset_hash = a.dataset_hash AND c.page_index = 0
                    JOIN trace_jobs AS j ON j.experiment_id = a.experiment_id
                    CROSS JOIN trace_storage_budget AS b
                    WHERE a.experiment_id = %s AND p.page_index = 0
                    """,
                    (experiment_id,),
                )
                (
                    artifact_bytes,
                    manifest,
                    point_bytes,
                    candle_bytes,
                    stored_candles,
                    retained_bytes,
                    budget_retained_bytes,
                    job_retained_bytes,
                    candle_snapshot_bytes,
                ) = await cursor.fetchone()
            assert artifact_bytes == (
                _canonical_size(first_body)
                + _canonical_size(manifest)
                + _canonical_size(status_body)
            )
            assert retained_bytes == (
                point_bytes + _canonical_size(manifest) + _canonical_size(status_body)
            )
            assert candle_bytes == _canonical_size(stored_candles)
            assert budget_retained_bytes == job_retained_bytes + candle_snapshot_bytes

            reused = await client.post(f"/api/experiments/{experiment_id}/trace")
            assert reused.status_code == 200, reused.text
            assert reused.json()["status"] == "available"

            changed = replace(candles[2], close=Decimal("119"))
            with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
                CandleRepository(connection).upsert(changed)
            second_page_read = await client.get(page_path)
            assert second_page_read.json()["candles"] == first_body["candles"]
    finally:
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            for candle in candles:
                CandleRepository(connection).upsert(candle)
        if worker.returncode is None:
            worker.terminate()
            try:
                await asyncio.wait_for(worker.wait(), timeout=3)
            except TimeoutError:
                worker.kill()
                await worker.wait()
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as cleanup:
            await clean_experiment(cleanup, experiment_id)
