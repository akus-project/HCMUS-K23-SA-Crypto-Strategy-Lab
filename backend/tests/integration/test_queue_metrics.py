from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
from psycopg import AsyncConnection
from test_trace_api import clean_experiment, create_experiment

from lab.api import app
from lab.search.queue import DurationHistogram, PostgresJobQueue, QueueMetrics
from lab.trace.queue import PostgresTraceQueue

OBSERVED_AT = datetime(2035, 1, 1, tzinfo=UTC)
EMPTY_HISTOGRAM = DurationHistogram((0, 0, 0, 0, 0, 0), 0, 0)


async def snapshot() -> QueueMetrics:
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        return await PostgresJobQueue(connection).metrics(now=OBSERVED_AT)


@pytest_asyncio.fixture
async def trace_job() -> AsyncIterator[tuple[AsyncConnection, UUID]]:
    experiment_id, _ = await create_experiment()
    job_id = uuid4()
    async with await AsyncConnection.connect(
        os.environ["MIGRATION_DATABASE_URL"], autocommit=True
    ) as connection:
        try:
            await connection.execute(
                """
                INSERT INTO trace_jobs (id, experiment_id, state, created_at, run_after)
                VALUES (%s, %s, 'queued', %s, %s)
                """,
                (
                    job_id,
                    experiment_id,
                    OBSERVED_AT - timedelta(seconds=120),
                    OBSERVED_AT,
                ),
            )
            yield connection, job_id
        finally:
            await connection.execute("DELETE FROM trace_jobs WHERE id = %s", (job_id,))
            await clean_experiment(connection, experiment_id)


@pytest.mark.asyncio
async def test_trace_metrics_follow_claim_retry_backoff_and_reclaim(
    trace_job: tuple[AsyncConnection, UUID],
) -> None:
    connection, job_id = trace_job
    queued = await snapshot()
    assert queued.jobs[("trace_build", "queued")] == 1
    assert queued.attempts[("trace_build", "queued")] == 0
    assert queued.oldest_ready_seconds["trace_build"] == 120

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as worker:
        queue = PostgresTraceQueue(worker)
        job = await queue.claim_in_transaction("metrics-worker", now=OBSERVED_AT)
        await worker.commit()
        assert job is not None and job.id == job_id
        running = await snapshot()
        assert running.jobs[("trace_build", "running")] == 1
        assert running.attempts[("trace_build", "running")] == 1
        assert running.oldest_ready_seconds.get("trace_build", 0) == 0

        assert await queue.retry(
            job, worker_id="metrics-worker", error="transient", now=OBSERVED_AT
        )
        delayed = await snapshot()
        assert delayed.jobs[("trace_build", "queued")] == 1
        assert delayed.attempts[("trace_build", "queued")] == 1
        assert delayed.oldest_ready_seconds.get("trace_build", 0) == 0

        due_at = OBSERVED_AT + timedelta(seconds=5)
        due = await PostgresJobQueue(worker).metrics(now=due_at)
        assert due.oldest_ready_seconds["trace_build"] == 125
        reclaimed = await queue.claim_in_transaction("metrics-worker", now=due_at)
        await worker.commit()
        assert reclaimed is not None and reclaimed.attempts == 2
        retried = await snapshot()
        assert retried.attempts[("trace_build", "running")] == 2

    cursor = await connection.execute("SELECT state FROM trace_jobs WHERE id = %s", (job_id,))
    assert await cursor.fetchone() == ("running",)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state", "result_status", "failure_code", "outcome"),
    [
        ("succeeded", "available", None, "success"),
        ("succeeded", "unavailable", None, "success"),
        ("failed", "failed", "trace_failed", "infrastructure_failure"),
        ("failed", "failed", "trace_deadline_exceeded", "infrastructure_failure"),
    ],
)
async def test_trace_terminal_metrics_classify_outcomes_and_render_fixed_labels(
    trace_job: tuple[AsyncConnection, UUID],
    state: str,
    result_status: str,
    failure_code: str | None,
    outcome: str,
) -> None:
    connection, job_id = trace_job
    before = await snapshot()
    await connection.execute(
        """
        UPDATE trace_jobs SET state = %s, result_status = %s, failure_code = %s, reason = %s,
            attempts = 3, started_at = %s, completed_at = %s
        WHERE id = %s
        """,
        (
            state,
            result_status,
            failure_code,
            "incomplete_history" if result_status == "unavailable" else None,
            OBSERVED_AT - timedelta(seconds=5),
            OBSERVED_AT,
            job_id,
        ),
    )
    after = await snapshot()
    assert after.jobs[("trace_build", state)] == before.jobs.get(("trace_build", state), 0) + 1
    assert after.attempts[("trace_build", state)] == (
        before.attempts.get(("trace_build", state), 0) + 3
    )
    assert after.candidate_failures.get("trace_build", 0) == 0
    assert after.infrastructure_failures.get("trace_build", 0) == (
        before.infrastructure_failures.get("trace_build", 0) + int(state == "failed")
    )
    previous = before.durations.get(("trace_build", outcome), EMPTY_HISTOGRAM)
    histogram = after.durations[("trace_build", outcome)]
    assert histogram.bucket_counts == tuple(
        count + increment
        for count, increment in zip(previous.bucket_counts, (0, 1, 1, 1, 1, 1), strict=True)
    )
    assert histogram.total_seconds == pytest.approx(previous.total_seconds + 5)
    assert histogram.count == previous.count + 1

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=0.0.4")
    assert (
        f'csl_queue_jobs{{job_class="trace_build",state="{state}"}} '
        f"{after.jobs[('trace_build', state)]}"
    ) in response.text
    assert (
        f'csl_queue_job_duration_seconds_bucket{{job_class="trace_build",'
        f'outcome="{outcome}",le="+Inf"}} {histogram.count}'
    ) in response.text
    assert (
        f'csl_queue_job_duration_seconds_sum{{job_class="trace_build",'
        f'outcome="{outcome}"}} {histogram.total_seconds:g}'
    ) in response.text
    for identifier in ("request_id", "run_id", "job_id", "experiment_id", str(job_id)):
        assert identifier not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("duration", "buckets"),
    [
        (0, (1, 1, 1, 1, 1, 1)),
        (1, (1, 1, 1, 1, 1, 1)),
        (5, (0, 1, 1, 1, 1, 1)),
        (15, (0, 0, 1, 1, 1, 1)),
        (30, (0, 0, 0, 1, 1, 1)),
        (60, (0, 0, 0, 0, 1, 1)),
        (300, (0, 0, 0, 0, 0, 1)),
        (301, (0, 0, 0, 0, 0, 0)),
    ],
)
async def test_trace_duration_buckets_are_cumulative_at_boundaries(
    trace_job: tuple[AsyncConnection, UUID], duration: int, buckets: tuple[int, ...]
) -> None:
    connection, job_id = trace_job
    before = await snapshot()
    await connection.execute(
        """
        UPDATE trace_jobs SET state = 'succeeded', result_status = 'available',
            attempts = 1, started_at = %s, completed_at = %s WHERE id = %s
        """,
        (OBSERVED_AT - timedelta(seconds=duration), OBSERVED_AT, job_id),
    )
    after = await snapshot()
    previous = before.durations.get(("trace_build", "success"), EMPTY_HISTOGRAM)
    histogram = after.durations[("trace_build", "success")]
    assert histogram.bucket_counts == tuple(
        count + increment for count, increment in zip(previous.bucket_counts, buckets, strict=True)
    )
    assert histogram.total_seconds == pytest.approx(previous.total_seconds + duration)
    assert histogram.count == previous.count + 1


@pytest.mark.asyncio
@pytest.mark.parametrize("stale_start", [False, True])
async def test_trace_preflight_unavailable_does_not_create_execution_duration(
    trace_job: tuple[AsyncConnection, UUID], stale_start: bool
) -> None:
    connection, job_id = trace_job
    before = await snapshot()
    await connection.execute(
        """
        UPDATE trace_jobs SET state = 'succeeded', result_status = 'unavailable',
            reason = 'trace_limit_exceeded', attempts = %s, started_at = %s, completed_at = %s
        WHERE id = %s
        """,
        (
            3 if stale_start else 0,
            OBSERVED_AT - timedelta(seconds=60) if stale_start else None,
            OBSERVED_AT,
            job_id,
        ),
    )
    after = await snapshot()
    assert after.jobs[("trace_build", "succeeded")] == (
        before.jobs.get(("trace_build", "succeeded"), 0) + 1
    )
    assert after.durations == before.durations


@pytest.mark.asyncio
@pytest.mark.parametrize("missing_timestamp", ["started_at", "completed_at"])
async def test_trace_terminal_without_execution_timestamps_has_no_duration(
    trace_job: tuple[AsyncConnection, UUID], missing_timestamp: str
) -> None:
    connection, job_id = trace_job
    before = await snapshot()
    await connection.execute(
        """
        UPDATE trace_jobs SET state = 'failed', result_status = 'failed',
            started_at = %s, completed_at = %s WHERE id = %s
        """,
        (
            None if missing_timestamp == "started_at" else OBSERVED_AT - timedelta(seconds=1),
            None if missing_timestamp == "completed_at" else OBSERVED_AT,
            job_id,
        ),
    )
    after = await snapshot()
    assert after.jobs[("trace_build", "failed")] == (
        before.jobs.get(("trace_build", "failed"), 0) + 1
    )
    assert after.durations == before.durations


@pytest.mark.asyncio
async def test_trace_regeneration_replaces_terminal_observations_without_changing_search_metrics(
    trace_job: tuple[AsyncConnection, UUID],
) -> None:
    connection, job_id = trace_job
    run_id, search_job_id = uuid4(), uuid4()
    try:
        await connection.execute(
            "INSERT INTO search_runs (id, state, seed, inputs, limits) "
            "VALUES (%s, 'running', 17, '{}', '{}')",
            (run_id,),
        )
        await connection.execute(
            """
            INSERT INTO jobs (id, run_id, job_class, state, attempts, payload,
                              started_at, completed_at)
            VALUES (%s, %s, 'candidate_evaluation', 'succeeded', 2,
                    '{"outcome":{"failure":"invalid candidate"}}', %s, %s)
            """,
            (search_job_id, run_id, OBSERVED_AT - timedelta(seconds=5), OBSERVED_AT),
        )
        baseline = await snapshot()
        await connection.execute(
            """
            UPDATE trace_jobs SET state = 'failed', result_status = 'failed',
                attempts = 3, started_at = %s, completed_at = %s WHERE id = %s
            """,
            (OBSERVED_AT - timedelta(seconds=2), OBSERVED_AT, job_id),
        )
        terminal = await snapshot()
        assert terminal.infrastructure_failures["trace_build"] == (
            baseline.infrastructure_failures.get("trace_build", 0) + 1
        )
        assert terminal.durations[("trace_build", "infrastructure_failure")].count == (
            baseline.durations.get(("trace_build", "infrastructure_failure"), EMPTY_HISTOGRAM).count
            + 1
        )
        await connection.execute(
            """
            UPDATE trace_jobs SET generation = generation + 1, state = 'queued', attempts = 0,
                result_status = NULL, started_at = NULL, completed_at = NULL WHERE id = %s
            """,
            (job_id,),
        )
        regenerated = await snapshot()
        assert regenerated.jobs == baseline.jobs
        assert regenerated.attempts == baseline.attempts
        assert regenerated.infrastructure_failures == baseline.infrastructure_failures
        assert regenerated.candidate_failures == baseline.candidate_failures
        assert regenerated.durations == baseline.durations
        assert regenerated.oldest_ready_seconds["trace_build"] == 120
        assert (
            terminal.jobs[("candidate_evaluation", "succeeded")]
            == baseline.jobs[("candidate_evaluation", "succeeded")]
        )
        assert (
            terminal.durations[("candidate_evaluation", "candidate_failure")]
            == baseline.durations[("candidate_evaluation", "candidate_failure")]
        )
    finally:
        await connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
