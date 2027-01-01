"""PostgreSQL-backed durable search jobs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import TYPE_CHECKING, cast
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.types.json import Json, Jsonb

from lab.config import search_global_active_evaluations
from lab.strategy.persistence import StrategyDefinitionRepository

if TYPE_CHECKING:
    from lab.trace.queue import TraceBuildJob

JOB_CLASSES = ("search_step", "candidate_evaluation", "trace_build")
LEASE_SECONDS = 30
MAX_ATTEMPTS = 3
RETRY_DELAYS_SECONDS = {1: 5, 2: 30}


@dataclass(frozen=True, slots=True)
class Job:
    id: UUID
    run_id: UUID
    job_class: str
    candidate_index: int | None
    payload: Mapping[str, object]
    state: str
    attempts: int
    run_after: datetime
    lock_owner: str | None
    lease_expires_at: datetime | None
    last_error: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class DurationHistogram:
    bucket_counts: tuple[int, ...]
    total_seconds: float
    count: int


@dataclass(frozen=True, slots=True)
class QueueMetrics:
    jobs: Mapping[tuple[str, str], int]
    oldest_ready_seconds: Mapping[str, float]
    attempts: Mapping[tuple[str, str], int]
    candidate_failures: Mapping[str, int]
    infrastructure_failures: Mapping[str, int]
    durations: Mapping[tuple[str, str], DurationHistogram]


class PostgresJobQueue:
    """Claim jobs with short transactions and an owner-fenced lease."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def metrics(self, *, now: datetime | None = None) -> QueueMetrics:
        observed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            await self._connection.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
            )
            cursor = await self._connection.execute(
                """
                SELECT job_class, state, count(*), sum(attempts)
                FROM (
                    SELECT job_class, state, attempts FROM jobs
                    UNION ALL
                    SELECT 'trace_build', state, attempts FROM trace_jobs
                ) AS queue_jobs
                GROUP BY job_class, state
                """
            )
            jobs: dict[tuple[str, str], int] = {}
            attempts: dict[tuple[str, str], int] = {}
            for job_class, state, count, attempt_count in await cursor.fetchall():
                jobs[job_class, state] = count
                attempts[job_class, state] = attempt_count

            cursor = await self._connection.execute(
                """
                SELECT jobs.job_class,
                       GREATEST(0, EXTRACT(EPOCH FROM (%s - min(jobs.created_at))))
                FROM jobs
                JOIN search_runs ON search_runs.id = jobs.run_id
                WHERE jobs.state = 'queued' AND jobs.run_after <= %s
                  AND (
                      (jobs.job_class = 'search_step'
                       AND search_runs.state IN ('queued', 'running'))
                      OR
                      (jobs.job_class = 'candidate_evaluation' AND search_runs.state = 'running')
                  )
                GROUP BY jobs.job_class
                UNION ALL
                SELECT 'trace_build',
                       GREATEST(0, EXTRACT(EPOCH FROM (%s - min(created_at))))
                FROM trace_jobs
                WHERE state = 'queued' AND run_after <= %s
                HAVING count(*) > 0
                """,
                (observed_at, observed_at, observed_at, observed_at),
            )
            oldest_ready = {job_class: float(age) for job_class, age in await cursor.fetchall()}

            cursor = await self._connection.execute(
                """
                SELECT job_class,
                       count(*) FILTER (
                           WHERE state = 'succeeded' AND job_class = 'candidate_evaluation'
                             AND payload::jsonb #>> '{outcome,failure}' IS NOT NULL
                       ),
                       count(*) FILTER (WHERE state = 'failed')
                FROM jobs
                GROUP BY job_class
                UNION ALL
                SELECT 'trace_build', 0, count(*) FILTER (WHERE state = 'failed')
                FROM trace_jobs
                """
            )
            candidate_failures: dict[str, int] = {}
            infrastructure_failures: dict[str, int] = {}
            for job_class, candidate_count, infrastructure_count in await cursor.fetchall():
                candidate_failures[job_class] = candidate_count
                infrastructure_failures[job_class] = infrastructure_count

            cursor = await self._connection.execute(
                """
                WITH terminal_jobs AS (
                    SELECT job_class,
                           CASE
                               WHEN state = 'failed' THEN 'infrastructure_failure'
                               WHEN job_class = 'candidate_evaluation'
                                    AND payload::jsonb #>> '{outcome,failure}' IS NOT NULL
                                   THEN 'candidate_failure'
                               ELSE 'success'
                           END AS outcome,
                           EXTRACT(EPOCH FROM (completed_at - started_at)) AS duration
                    FROM jobs
                    WHERE state IN ('succeeded', 'failed')
                      AND started_at IS NOT NULL AND completed_at IS NOT NULL
                    UNION ALL
                    SELECT 'trace_build',
                           CASE WHEN state = 'failed' THEN 'infrastructure_failure'
                                ELSE 'success' END,
                           EXTRACT(EPOCH FROM (completed_at - started_at))
                    FROM trace_jobs
                    WHERE state IN ('succeeded', 'failed')
                      AND started_at IS NOT NULL AND completed_at IS NOT NULL
                      AND reason IS DISTINCT FROM 'trace_limit_exceeded'
                )
                SELECT job_class, outcome,
                       count(*) FILTER (WHERE duration <= 1),
                       count(*) FILTER (WHERE duration <= 5),
                       count(*) FILTER (WHERE duration <= 15),
                       count(*) FILTER (WHERE duration <= 30),
                       count(*) FILTER (WHERE duration <= 60),
                       count(*) FILTER (WHERE duration <= 300),
                       sum(duration), count(*)
                FROM terminal_jobs
                GROUP BY job_class, outcome
                """
            )
            durations: dict[tuple[str, str], DurationHistogram] = {}
            for row in await cursor.fetchall():
                job_class, outcome = row[:2]
                durations[job_class, outcome] = DurationHistogram(
                    bucket_counts=tuple(row[2:8]),
                    total_seconds=float(row[8]),
                    count=row[9],
                )

        return QueueMetrics(
            jobs=jobs,
            oldest_ready_seconds=oldest_ready,
            attempts=attempts,
            candidate_failures=candidate_failures,
            infrastructure_failures=infrastructure_failures,
            durations=durations,
        )

    async def create_run(
        self,
        *,
        run_id: UUID,
        seed: int,
        inputs: Mapping[str, object],
        limits: Mapping[str, object],
        parallel_window: int | None = None,
        owner_id: str = "legacy:quarantine",
    ) -> None:
        if parallel_window is not None and not 1 <= parallel_window <= 4:
            raise ValueError("parallel_window must be between 1 and 4")
        async with self._connection.transaction():
            references = inputs.get("strategy_versions", [])
            if not isinstance(references, list):
                raise ValueError("strategy definition not found")
            definitions = StrategyDefinitionRepository(self._connection, owner_id=owner_id)
            for reference in references:
                if not isinstance(reference, dict):
                    raise ValueError("strategy definition not found")
                try:
                    await definitions.get(
                        UUID(str(reference["strategy_id"])), int(reference["version"])
                    )
                except (KeyError, TypeError, ValueError) as error:
                    raise ValueError("strategy definition not found") from error
            await self._connection.execute(
                """
                INSERT INTO search_runs
                    (id, state, seed, inputs, limits, parallel_window,
                     next_reserved_index, owner_id)
                VALUES (%s, 'queued', %s, %s, %s, %s, %s, %s)
                """,
                (
                    run_id,
                    seed,
                    Json(dict(inputs)),
                    Json(dict(limits)),
                    parallel_window,
                    0 if parallel_window is not None else None,
                    owner_id,
                ),
            )

    async def get_run(self, run_id: UUID, *, owner_id: str | None = None) -> dict[str, object]:
        names = (
            "id",
            "state",
            "seed",
            "inputs",
            "limits",
            "tested",
            "failure_count",
            "best_score",
            "no_improvement",
            "next_candidate_index",
            "current_candidate_index",
            "stop_reason",
            "created_at",
            "started_at",
            "active_since",
            "active_seconds",
            "completed_at",
            "parallel_window",
            "next_reserved_index",
            "run_generation",
            "stop_before_index",
            "duration_cutoff_at",
            "owner_id",
        )
        cursor = await self._connection.execute(
            """
            SELECT id, state, seed, inputs, limits, tested, failure_count, best_score,
                   no_improvement, next_candidate_index, current_candidate_index,
                    stop_reason, created_at, started_at, active_since, active_seconds, completed_at,
                    parallel_window, next_reserved_index, run_generation, stop_before_index,
                     duration_cutoff_at, owner_id
            FROM search_runs
            WHERE id = %s AND (
                %s::text IS NULL OR owner_id = %s OR
                (%s = 'demo:local-only' AND owner_id = 'legacy:quarantine')
            )
            """,
            (run_id, owner_id, owner_id, owner_id),
        )
        row = await cursor.fetchone()
        if row is None:
            raise KeyError("search run not found")
        run = dict(zip(names, row, strict=True))
        if run["parallel_window"] is None:
            run["reserved"] = run["next_candidate_index"] + (
                1 if run["current_candidate_index"] is not None else 0
            )
            run["evaluated"] = run["tested"]
            run["discarded"] = 0
        else:
            cursor = await self._connection.execute(
                """
                SELECT count(*) FILTER (WHERE evaluated_at IS NOT NULL),
                       count(*) FILTER (WHERE state = 'discarded')
                FROM jobs WHERE run_id = %s AND job_class = 'candidate_evaluation'
                """,
                (run_id,),
            )
            counts = await cursor.fetchone()
            assert counts is not None
            run["reserved"] = run["next_reserved_index"]
            run["evaluated"], run["discarded"] = counts
        run["accepted"] = run["tested"]
        run["failed"] = run["failure_count"]
        return run

    async def request_pause(
        self, run_id: UUID, *, owner_id: str | None = None, now: datetime | None = None
    ) -> str:
        now = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                "SELECT state FROM search_runs "
                "WHERE id = %s AND (%s::text IS NULL OR owner_id = %s) FOR UPDATE",
                (run_id, owner_id, owner_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("search run not found")
            state = cast(str, row[0])
            if state not in ("queued", "running"):
                return state
            cursor = await self._connection.execute(
                """
                SELECT 1 FROM jobs
                WHERE run_id = %s AND job_class = 'candidate_evaluation'
                  AND state = 'running' AND lease_expires_at > %s
                LIMIT 1
                """,
                (run_id, now),
            )
            active_candidate = await cursor.fetchone() is not None
            if not active_candidate:
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'succeeded', completed_at = %s
                    WHERE run_id = %s AND job_class = 'search_step' AND state = 'queued'
                    """,
                    (now, run_id),
                )
            target = "pause_requested" if active_candidate else "paused"
            await self._connection.execute(
                """
                UPDATE search_runs SET state = %s,
                    active_seconds = active_seconds + CASE WHEN %s = 'paused' THEN
                        GREATEST(0, EXTRACT(EPOCH FROM %s - active_since)) ELSE 0 END,
                    active_since = CASE WHEN %s = 'paused' THEN NULL ELSE active_since END
                WHERE id = %s
                """,
                (target, target, now, target, run_id),
            )
            return target

    async def resume(
        self, run_id: UUID, *, owner_id: str | None = None, now: datetime | None = None
    ) -> str:
        resumed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                "SELECT state FROM search_runs "
                "WHERE id = %s AND (%s::text IS NULL OR owner_id = %s) FOR UPDATE",
                (run_id, owner_id, owner_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("search run not found")
            if row[0] != "paused":
                return cast(str, row[0])
            await self._connection.execute(
                """
                UPDATE search_runs SET state = 'running',
                    active_since = CASE WHEN started_at IS NOT NULL THEN %s END,
                    run_generation = run_generation + CASE
                        WHEN parallel_window IS NOT NULL THEN 1 ELSE 0 END
                WHERE id = %s
                """,
                (resumed_at, run_id),
            )
            cursor = await self._connection.execute(
                """
                SELECT 1 FROM jobs
                WHERE run_id = %s
                  AND job_class IN ('search_step', 'candidate_evaluation')
                  AND state IN ('queued', 'running')
                LIMIT 1
                """,
                (run_id,),
            )
            if await cursor.fetchone() is None:
                await self.enqueue(run_id, "search_step", {}, run_after=resumed_at)
            return "running"

    async def enqueue(
        self,
        run_id: UUID,
        job_class: str,
        payload: Mapping[str, object],
        *,
        candidate_index: int | None = None,
        run_after: datetime | None = None,
    ) -> UUID:
        job_id = uuid4()
        async with self._connection.transaction():
            await self._connection.execute(
                """
                INSERT INTO jobs
                    (id, run_id, job_class, candidate_index, payload, state, run_after, owner_id)
                SELECT %s, run.id, %s, %s, %s, 'queued', COALESCE(%s, now()), run.owner_id
                FROM search_runs AS run WHERE run.id = %s
                """,
                (job_id, job_class, candidate_index, Json(dict(payload)), run_after, run_id),
            )
        return job_id

    async def claim_next(
        self,
        worker_id: str,
        *,
        now: datetime | None = None,
        run_id: UUID | None = None,
    ) -> Job | TraceBuildJob | None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1 to 128 characters")
        claimed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            await self._reclaim_expired(claimed_at, run_id=run_id)
            if run_id is None:
                from lab.trace.queue import PostgresTraceQueue

                await PostgresTraceQueue(self._connection).reclaim_expired_in_transaction(
                    now=claimed_at
                )
            cursor = await self._connection.execute(
                """
                SELECT last_job_class, last_run_id
                FROM queue_dispatch_state WHERE id = 1 FOR UPDATE
                """
            )
            row = await cursor.fetchone()
            if row is None:
                raise RuntimeError("queue dispatch cursor is missing")
            last_class = row[0]
            last_run_id = row[1]
            classes: tuple[str, ...] = JOB_CLASSES
            if last_class in JOB_CLASSES:
                index = JOB_CLASSES.index(last_class)
                classes = JOB_CLASSES[index + 1 :] + JOB_CLASSES[: index + 1]

            for job_class in classes:
                if job_class == "trace_build":
                    if run_id is not None:
                        continue
                    from lab.trace.queue import PostgresTraceQueue

                    trace_job = await PostgresTraceQueue(self._connection).claim_in_transaction(
                        worker_id, now=claimed_at
                    )
                    if trace_job is None:
                        continue
                    await self._connection.execute(
                        "UPDATE queue_dispatch_state SET last_job_class = %s WHERE id = 1",
                        (job_class,),
                    )
                    return trace_job
                parallel_capacity = True
                if job_class == "candidate_evaluation":
                    cursor = await self._connection.execute(
                        """
                        SELECT count(*) FROM jobs
                        WHERE job_class = 'candidate_evaluation' AND state = 'running'
                          AND lease_expires_at > %s
                        """,
                        (claimed_at,),
                    )
                    active = await cursor.fetchone()
                    assert active is not None
                    parallel_capacity = active[0] < search_global_active_evaluations()
                cursor = await self._connection.execute(
                    """
                    SELECT job.id, job.run_id, job.job_class, job.candidate_index, job.payload,
                           job.state, job.attempts, job.run_after, job.lock_owner,
                           job.lease_expires_at, job.last_error, job.created_at,
                           job.started_at, job.completed_at, run.owner_id
                    FROM jobs AS job
                    JOIN search_runs AS run ON run.id = job.run_id
                    LEFT JOIN owner_dispatch_state AS ods ON ods.owner_id = run.owner_id
                    WHERE job.job_class = %s AND job.state = 'queued' AND job.run_after <= %s
                      AND (%s::uuid IS NULL OR job.run_id = %s::uuid)
                      AND (job.job_class <> 'candidate_evaluation'
                           OR run.parallel_window IS NULL OR %s::boolean)
                      AND (
                        (job.job_class = 'search_step' AND run.state IN ('queued', 'running'))
                        OR (job.job_class = 'candidate_evaluation' AND run.state = 'running')
                      )
                    ORDER BY
                        ods.last_dispatched_at ASC NULLS FIRST,
                        CASE WHEN job.job_class = 'candidate_evaluation'
                                   AND run.parallel_window IS NOT NULL
                                   AND job.run_id <= %s::uuid THEN 1 ELSE 0 END,
                        CASE WHEN job.job_class = 'candidate_evaluation'
                                   AND run.parallel_window IS NOT NULL THEN job.run_id END,
                        CASE WHEN job.job_class = 'candidate_evaluation'
                                   AND run.parallel_window IS NOT NULL THEN job.candidate_index END,
                        job.created_at, job.id
                    FOR UPDATE OF job, run SKIP LOCKED
                    LIMIT 1
                    """,
                    (job_class, claimed_at, run_id, run_id, parallel_capacity, last_run_id),
                )
                job_row = await cursor.fetchone()
                if job_row is None:
                    continue
                lease_expires_at = claimed_at + timedelta(seconds=LEASE_SECONDS)
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'running', attempts = attempts + 1,
                        lock_owner = %s, lease_expires_at = %s, started_at = %s, last_error = NULL,
                        lease_generation = (SELECT run_generation FROM search_runs WHERE id = %s)
                    WHERE id = %s
                    """,
                    (worker_id, lease_expires_at, claimed_at, job_row[1], job_row[0]),
                )
                await self._connection.execute(
                    """
                    INSERT INTO owner_dispatch_state (owner_id, last_dispatched_at)
                    VALUES (%s, %s)
                    ON CONFLICT (owner_id)
                    DO UPDATE SET last_dispatched_at = EXCLUDED.last_dispatched_at
                    """,
                    (job_row[14], claimed_at),
                )
                await self._connection.execute(
                    "UPDATE queue_dispatch_state SET last_job_class = %s WHERE id = 1",
                    (job_class,),
                )
                if job_class == "candidate_evaluation":
                    await self._connection.execute(
                        "UPDATE queue_dispatch_state SET last_run_id = %s WHERE id = 1",
                        (job_row[1],),
                    )
                return Job(
                    id=job_row[0],
                    run_id=job_row[1],
                    job_class=job_row[2],
                    candidate_index=job_row[3],
                    payload=job_row[4],
                    state="running",
                    attempts=job_row[6] + 1,
                    run_after=job_row[7],
                    lock_owner=worker_id,
                    lease_expires_at=lease_expires_at,
                    last_error=None,
                    created_at=job_row[11],
                    started_at=claimed_at,
                    completed_at=job_row[13],
                )
        return None

    async def renew(self, job_id: UUID, *, worker_id: str, now: datetime | None = None) -> bool:
        renewed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                UPDATE jobs SET lease_expires_at = %s
                WHERE id = %s AND state = 'running' AND lock_owner = %s
                  AND lease_expires_at > %s
                """,
                (renewed_at + timedelta(seconds=LEASE_SECONDS), job_id, worker_id, renewed_at),
            )
            return cursor.rowcount == 1

    async def owns_lease(
        self, job_id: UUID, *, worker_id: str, now: datetime | None = None
    ) -> bool:
        observed_at = now or datetime.now(UTC)
        cursor = await self._connection.execute(
            """
            SELECT 1 FROM jobs
            WHERE id = %s AND state = 'running' AND lock_owner = %s
              AND lease_expires_at > %s
            FOR UPDATE
            """,
            (job_id, worker_id, observed_at),
        )
        return await cursor.fetchone() is not None

    async def acknowledge(
        self, job_id: UUID, *, worker_id: str, now: datetime | None = None
    ) -> bool:
        completed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                UPDATE jobs SET state = 'succeeded', lock_owner = NULL,
                    lease_expires_at = NULL, completed_at = %s
                WHERE id = %s AND state = 'running' AND lock_owner = %s
                  AND lease_expires_at > %s
                """,
                (completed_at, job_id, worker_id, completed_at),
            )
            return cursor.rowcount == 1

    async def complete_candidate(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        score: float | None,
        failure: str | None,
        experiment_id: UUID | None = None,
        now: datetime | None = None,
    ) -> bool:
        completed_at = now or datetime.now(UTC)
        if score is not None and not isfinite(score):
            raise ValueError("candidate score must be finite")
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT run_id, candidate_index FROM jobs
                WHERE id = %s AND job_class = 'candidate_evaluation' AND state = 'running'
                  AND lock_owner = %s AND lease_expires_at > %s
                FOR UPDATE
                """,
                (job_id, worker_id, completed_at),
            )
            job = await cursor.fetchone()
            if job is None:
                return False
            run_id, candidate_index = job
            cursor = await self._connection.execute(
                """
                SELECT state, tested, failure_count, best_score, no_improvement
                FROM search_runs WHERE id = %s FOR UPDATE
                """,
                (run_id,),
            )
            run = await cursor.fetchone()
            if run is None or run[0] not in ("running", "pause_requested"):
                return False
            state, tested, failure_count, best_score, no_improvement = run
            improved = score is not None and (best_score is None or score > best_score)
            if improved:
                best_score, no_improvement = score, 0
            else:
                no_improvement += 1
            outcome = {
                "score": score,
                "failure": failure,
                "experiment_id": str(experiment_id) if experiment_id is not None else None,
            }
            await self._connection.execute(
                """
                UPDATE jobs SET state = 'succeeded',
                    payload = (payload::jsonb || %s::jsonb)::json,
                    lock_owner = NULL, lease_expires_at = NULL, completed_at = %s
                WHERE id = %s
                """,
                (Json({"outcome": outcome}), completed_at, job_id),
            )
            next_state = "paused" if state == "pause_requested" else "running"
            await self._connection.execute(
                """
                UPDATE search_runs SET state = %s, tested = %s, failure_count = %s,
                    best_score = %s, no_improvement = %s, next_candidate_index = %s,
                    current_candidate_index = NULL,
                    active_seconds = active_seconds + CASE WHEN %s = 'paused' THEN
                        GREATEST(0, EXTRACT(EPOCH FROM %s - active_since)) ELSE 0 END,
                    active_since = CASE WHEN %s = 'paused' THEN NULL ELSE active_since END
                WHERE id = %s
                """,
                (
                    next_state,
                    tested + 1,
                    failure_count + (failure is not None),
                    best_score,
                    no_improvement,
                    candidate_index + 1,
                    next_state,
                    completed_at,
                    next_state,
                    run_id,
                ),
            )
            if next_state == "running":
                await self._enqueue_step_if_absent(run_id, completed_at)
            return True

    async def stage_parallel_candidate(
        self,
        job: Job,
        *,
        worker_id: str,
        outcome: Mapping[str, object],
        now: datetime,
    ) -> bool:
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                "SELECT state, run_generation FROM search_runs WHERE id = %s FOR UPDATE",
                (job.run_id,),
            )
            run = await cursor.fetchone()
            if run is None or run[0] not in ("running", "pause_requested"):
                return False
            cursor = await self._connection.execute(
                """
                UPDATE jobs SET state = 'succeeded', outcome = %s, evaluated_at = %s,
                    completed_at = %s, lock_owner = NULL, lease_expires_at = NULL
                WHERE id = %s AND run_id = %s AND candidate_index = %s
                  AND state = 'running' AND lock_owner = %s AND lease_expires_at > %s
                  AND lease_generation = %s
                """,
                (
                    Jsonb(dict(outcome)),
                    now,
                    now,
                    job.id,
                    job.run_id,
                    job.candidate_index,
                    worker_id,
                    now,
                    run[1],
                ),
            )
            if cursor.rowcount != 1:
                return False
            if run[0] == "running":
                await self._enqueue_step_if_absent(job.run_id, now)
            return True

    async def retry(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        error: str,
        now: datetime | None = None,
    ) -> str | None:
        failed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT run_id, job_class, attempts FROM jobs
                WHERE id = %s AND state = 'running' AND lock_owner = %s
                  AND lease_expires_at > %s FOR UPDATE
                """,
                (job_id, worker_id, failed_at),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            run_id, job_class, attempts = row
            if attempts >= MAX_ATTEMPTS:
                await self._fail_run(run_id, failed_at, error[:2000])
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'failed', lock_owner = NULL,
                        lease_expires_at = NULL, last_error = %s, completed_at = %s
                    WHERE id = %s
                    """,
                    (error[:2000], failed_at, job_id),
                )
                return "failed"
            await self._connection.execute(
                """
                UPDATE jobs SET state = 'queued', run_after = %s, lock_owner = NULL,
                    lease_expires_at = NULL, last_error = %s
                WHERE id = %s
                """,
                (
                    failed_at + timedelta(seconds=RETRY_DELAYS_SECONDS[attempts]),
                    error[:2000],
                    job_id,
                ),
            )
            if job_class == "candidate_evaluation":
                await self._acknowledge_pause_if_idle(run_id, failed_at)
            return "queued"

    async def fail_run(self, run_id: UUID, *, reason: str, job_id: UUID | None = None) -> None:
        now = datetime.now(UTC)
        async with self._connection.transaction():
            await self._fail_run(run_id, now, reason[:2000], stop_reason=reason[:32])
            if job_id is not None:
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'failed', lock_owner = NULL,
                        lease_expires_at = NULL, last_error = %s, completed_at = %s
                    WHERE id = %s
                    """,
                    (reason[:2000], now, job_id),
                )

    async def fail_owned_job(self, job_id: UUID, *, worker_id: str, reason: str) -> bool:
        now = datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT run_id FROM jobs
                WHERE id = %s AND state = 'running' AND lock_owner = %s
                  AND lease_expires_at > %s
                FOR UPDATE
                """,
                (job_id, worker_id, now),
            )
            row = await cursor.fetchone()
            if row is None:
                return False
            run_id = cast(UUID, row[0])
            await self._fail_run(run_id, now, reason[:2000], stop_reason=reason[:32])
            await self._connection.execute(
                """
                UPDATE jobs SET state = 'failed', lock_owner = NULL,
                    lease_expires_at = NULL, last_error = %s, completed_at = %s
                WHERE id = %s
                """,
                (reason[:2000], now, job_id),
            )
            return True

    async def _enqueue_step_if_absent(self, run_id: UUID, run_after: datetime) -> None:
        await self._connection.execute(
            """
            INSERT INTO jobs (id, run_id, job_class, payload, state, run_after, owner_id)
            SELECT %s, run.id, 'search_step', %s, 'queued', %s, run.owner_id
            FROM search_runs AS run
            WHERE run.id = %s AND NOT EXISTS (
              SELECT 1 FROM jobs WHERE run_id = %s AND job_class = 'search_step'
                AND state IN ('queued', 'running')
            )
            """,
            (uuid4(), Json({}), run_after, run_id, run_id),
        )

    async def _fail_run(
        self,
        run_id: UUID,
        failed_at: datetime,
        error: str,
        *,
        stop_reason: str = "infrastructure_failure",
    ) -> None:
        await self._connection.execute(
            """
            UPDATE search_runs SET state = 'failed', stop_reason = %s,
                completed_at = %s, current_candidate_index = NULL, active_since = NULL
            WHERE id = %s AND state NOT IN ('completed', 'failed')
            """,
            (stop_reason, failed_at, run_id),
        )
        await self._connection.execute(
            """
            UPDATE jobs SET state = 'failed', lock_owner = NULL, lease_expires_at = NULL,
                last_error = COALESCE(last_error, %s), completed_at = %s
            WHERE run_id = %s AND state IN ('queued', 'running')
            """,
            (error, failed_at, run_id),
        )

    async def _acknowledge_pause_if_idle(self, run_id: UUID, now: datetime) -> None:
        await self._connection.execute(
            """
            UPDATE search_runs SET state = 'paused',
                active_seconds = active_seconds + COALESCE(
                    GREATEST(0, EXTRACT(EPOCH FROM %s - active_since)), 0
                ),
                active_since = NULL
            WHERE id = %s AND state = 'pause_requested'
              AND NOT EXISTS (
                  SELECT 1 FROM jobs AS active
                  WHERE active.run_id = search_runs.id
                    AND active.job_class = 'candidate_evaluation'
                    AND active.state = 'running'
                    AND active.lease_expires_at > %s
              )
            """,
            (now, run_id, now),
        )

    async def _reclaim_expired(self, now: datetime, *, run_id: UUID | None = None) -> None:
        cursor = await self._connection.execute(
            """
            SELECT id, run_id, job_class, attempts FROM jobs
            WHERE state = 'running' AND lease_expires_at <= %s
              AND (%s::uuid IS NULL OR run_id = %s::uuid)
            ORDER BY lease_expires_at, id
            FOR UPDATE SKIP LOCKED
            """,
            (now, run_id, run_id),
        )
        for job_id, job_run_id, job_class, attempts in await cursor.fetchall():
            cursor = await self._connection.execute(
                "SELECT id FROM search_runs WHERE id = %s FOR UPDATE SKIP LOCKED",
                (job_run_id,),
            )
            if await cursor.fetchone() is None:
                continue
            if attempts >= MAX_ATTEMPTS:
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'failed', lock_owner = NULL,
                        lease_expires_at = NULL,
                        last_error = 'worker lease expired after maximum attempts',
                        completed_at = %s
                    WHERE id = %s
                    """,
                    (now, job_id),
                )
                await self._fail_run(job_run_id, now, "worker lease expired after maximum attempts")
                continue
            await self._connection.execute(
                """
                UPDATE jobs SET state = 'queued', run_after = %s, lock_owner = NULL,
                    lease_expires_at = NULL, last_error = 'worker lease expired'
                WHERE id = %s
                """,
                (now + timedelta(seconds=RETRY_DELAYS_SECONDS[attempts]), job_id),
            )
            if job_class == "candidate_evaluation":
                await self._acknowledge_pause_if_idle(job_run_id, now)
