"""PostgreSQL search progress, bounded job claims, and transactional results."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from typing import Any
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from lab.search.bounds import SearchProgress
from lab.search.models import Job, SearchRequest
from lab.search.random import Candidate

_LEASE_SECONDS = 30
_MAX_ATTEMPTS = 3


class _ExpiredClaim(Exception):
    pass


class SearchRepository:
    def __init__(self, connection: AsyncConnection) -> None:
        self.connection = connection

    async def _rows(self, sql: str, parameters: tuple[object, ...] = ()) -> list[dict[str, Any]]:
        async with self.connection.cursor(row_factory=dict_row) as cursor:
            await cursor.execute(sql, parameters)
            return await cursor.fetchall()

    async def _lock(self) -> None:
        await self.connection.execute("SELECT pg_advisory_xact_lock(hashtext('lab.search.jobs'))")

    async def _enqueue(self, run_id: UUID, kind: str, ordinal: int) -> None:
        await self.connection.execute(
            """INSERT INTO jobs (id, run_id, kind, ordinal, status)
               VALUES (%s, %s, %s, %s, 'queued')""",
            (uuid4(), run_id, kind, ordinal),
        )

    async def create(self, settings: SearchRequest, dataset_hash: str) -> UUID:
        settings.limits()
        run_id = uuid4()
        async with self.connection.transaction():
            await self.connection.execute(
                """INSERT INTO search_runs (id, inputs, dataset_hash, status, active_since)
                   VALUES (%s, %s, %s, 'running', clock_timestamp())""",
                (run_id, Jsonb(settings.model_dump(mode="json")), dataset_hash),
            )
            await self._enqueue(run_id, "search.run", 0)
        return run_id

    async def _run(self, run_id: UUID) -> dict[str, Any]:
        rows = await self._rows(
            """SELECT *, elapsed_seconds + COALESCE(
                   EXTRACT(EPOCH FROM clock_timestamp() - active_since), 0) AS elapsed
               FROM search_runs WHERE id = %s""",
            (run_id,),
        )
        if not rows:
            raise KeyError(run_id)
        return rows[0]

    async def settings(self, run_id: UUID) -> tuple[SearchRequest, str]:
        run = await self._run(run_id)
        return SearchRequest.model_validate(run["inputs"]), str(run["dataset_hash"])

    async def read(self, run_id: UUID) -> dict[str, object]:
        async with self.connection.transaction():
            await self._lock()
            run = await self._run(run_id)
            candidates = await self._rows(
                """SELECT ordinal, members, experiment_id, error FROM search_candidates
                   WHERE run_id = %s ORDER BY ordinal""",
                (run_id,),
            )
        active = run["status"] in {"running", "pausing"}
        return {
            "id": run_id,
            "status": run["status"],
            "tested": run["tested"],
            "failed": run["failed"],
            "best": run["best"],
            "stop_reason": run["stop_reason"],
            "elapsed_seconds": float(run["elapsed"]),
            "seed": run["inputs"]["seed"],
            "dataset_hash": run["dataset_hash"],
            "current_candidate": next(
                (entry for entry in candidates if active and entry["ordinal"] == run["tested"]),
                None,
            ),
            "candidates": candidates[: run["tested"]],
        }

    async def members(self, job: Job) -> Candidate:
        rows = await self._rows(
            "SELECT members FROM search_candidates WHERE run_id = %s AND ordinal = %s",
            (job.run_id, job.ordinal),
        )
        return Candidate(
            tuple((UUID(identity), version) for identity, version in rows[0]["members"])
        )

    async def pause(self, run_id: UUID) -> str:
        async with self.connection.transaction():
            await self._lock()
            run = await self._run(run_id)
            if run["status"] == "running":
                await self.connection.execute(
                    "UPDATE search_runs SET status = 'pausing' WHERE id = %s", (run_id,)
                )
                await self._acknowledge_pauses()
                run = await self._run(run_id)
            return str(run["status"])

    async def resume(self, run_id: UUID) -> str:
        async with self.connection.transaction():
            await self._lock()
            run = await self._run(run_id)
            if run["status"] == "paused":
                await self.connection.execute(
                    """UPDATE search_runs SET status = 'running', active_since = clock_timestamp()
                       WHERE id = %s""",
                    (run_id,),
                )
                return "running"
            return str(run["status"])

    async def _acknowledge_pauses(self) -> None:
        await self.connection.execute("""
            UPDATE search_runs AS run SET status = 'paused', active_since = NULL,
                elapsed_seconds = elapsed_seconds +
                    EXTRACT(EPOCH FROM clock_timestamp() - active_since)
            WHERE run.status = 'pausing' AND NOT EXISTS (
                SELECT 1 FROM jobs WHERE run_id = run.id AND status = 'claimed'
                    AND lease_until > clock_timestamp()
            )
        """)

    async def claim(self, kinds: Sequence[str], *, run_id: UUID | None = None) -> Job | None:
        async with self.connection.transaction():
            await self._lock()
            token = uuid4()
            rows = await self._rows(
                """WITH picked AS (
                    SELECT job.id FROM jobs AS job JOIN search_runs AS run ON run.id = job.run_id
                    WHERE job.status = 'queued' AND job.kind = ANY(%s)
                        AND job.run_after <= clock_timestamp() AND run.status = 'running'
                        AND (%s::uuid IS NULL OR run.id = %s)
                        AND COALESCE((run.inputs->>'max_duration_seconds')::float, 'Infinity') >
                            run.elapsed_seconds + EXTRACT(EPOCH FROM
                                clock_timestamp() - run.active_since)
                    ORDER BY (SELECT max(history.locked_at) FROM jobs AS history
                              WHERE history.kind = job.kind) NULLS FIRST,
                             job.kind, job.run_after, job.id
                    FOR UPDATE OF job SKIP LOCKED LIMIT 1
                )
                UPDATE jobs SET status = 'claimed', token = %s, attempts = attempts + 1,
                    locked_at = clock_timestamp(),
                    lease_until = clock_timestamp() + %s * interval '1 second'
                FROM picked WHERE jobs.id = picked.id
                RETURNING jobs.id, jobs.run_id, jobs.kind, jobs.ordinal, jobs.token""",
                (list(kinds), run_id, run_id, token, _LEASE_SECONDS),
            )
            return Job(**rows[0]) if rows else None

    async def renew(self, job: Job) -> None:
        await self.connection.execute(
            """UPDATE jobs SET lease_until = clock_timestamp() + %s * interval '1 second'
               WHERE id = %s AND token = %s AND status = 'claimed'
                   AND lease_until > clock_timestamp()
                   AND lease_until <= clock_timestamp() + %s * interval '1 second'""",
            (_LEASE_SECONDS, job.id, job.token, _LEASE_SECONDS // 2),
        )

    async def _valid(self, job: Job) -> bool:
        rows = await self._rows(
            """SELECT 1 FROM jobs WHERE id = %s AND token = %s AND status = 'claimed'
                   AND lease_until > clock_timestamp()""",
            (job.id, job.token),
        )
        return bool(rows)

    async def _done(self, job: Job) -> None:
        await self.connection.execute(
            "UPDATE jobs SET status = 'done', lease_until = NULL WHERE id = %s", (job.id,)
        )

    async def _finish(self, run_id: UUID, reason: str, *, failed: bool = False) -> None:
        await self.connection.execute(
            """UPDATE search_runs SET status = %s, stop_reason = %s, active_since = NULL,
                   elapsed_seconds = elapsed_seconds + COALESCE(
                       EXTRACT(EPOCH FROM clock_timestamp() - active_since), 0)
               WHERE id = %s""",
            ("failed" if failed else "completed", reason, run_id),
        )
        await self.connection.execute(
            """UPDATE jobs SET status = 'cancelled', lease_until = NULL
               WHERE run_id = %s AND status IN ('queued', 'claimed')""",
            (run_id,),
        )

    async def prepare(self, job: Job, candidate: Candidate | None) -> None:
        async with self.connection.transaction():
            await self._lock()
            if not await self._valid(job):
                return
            await self._done(job)
            if candidate is None:
                await self._finish(job.run_id, "space_exhausted")
            else:
                await self.connection.execute(
                    "INSERT INTO search_candidates (run_id, ordinal, members) VALUES (%s, %s, %s)",
                    (
                        job.run_id,
                        job.ordinal,
                        Jsonb([(str(key), v) for key, v in candidate.members]),
                    ),
                )
                await self._enqueue(job.run_id, "backtest.execute", job.ordinal)
            await self._acknowledge_pauses()

    async def record_success(
        self,
        job: Job,
        score: float,
        persist: Callable[[], Awaitable[UUID]],
    ) -> UUID | None:
        try:
            async with self.connection.transaction():
                await self._lock()
                if not await self._valid(job):
                    return None
                run = await self._run(job.run_id)
                if reason := _progress(run).check(elapsed_seconds=float(run["elapsed"])):
                    await self._finish(job.run_id, reason)
                    return None
                experiment_id = await persist()
                if not await self._valid(job):
                    raise _ExpiredClaim
                await self._record_result(job, score, experiment_id, None)
                return experiment_id
        except _ExpiredClaim:
            return None

    async def record_failure(self, job: Job, message: str) -> bool:
        async with self.connection.transaction():
            await self._lock()
            if not await self._valid(job):
                return False
            await self._record_result(job, None, None, message)
            return True

    async def _record_result(
        self,
        job: Job,
        score: float | None,
        experiment_id: UUID | None,
        error: str | None,
    ) -> None:
        await self._done(job)
        if job.kind == "search.run":
            await self._finish(job.run_id, "candidate_generation_failed", failed=True)
            return
        run = await self._run(job.run_id)
        progress = _progress(run)
        reason = progress.observe(score, elapsed_seconds=float(run["elapsed"]))
        await self.connection.execute(
            """UPDATE search_candidates SET experiment_id = %s, error = %s
               WHERE run_id = %s AND ordinal = %s""",
            (experiment_id, error, job.run_id, job.ordinal),
        )
        await self.connection.execute(
            """UPDATE search_runs SET tested = %s, failed = failed + %s, best = %s,
                   no_improvement = %s WHERE id = %s""",
            (
                progress.tested,
                int(error is not None),
                progress.best,
                progress.no_improvement,
                job.run_id,
            ),
        )
        if reason:
            await self._finish(job.run_id, reason)
        else:
            await self._enqueue(job.run_id, "search.run", progress.tested)
        await self._acknowledge_pauses()

    async def maintain(self) -> None:
        async with self.connection.transaction():
            await self._lock()
            expired_runs = await self._rows("""
                SELECT id FROM search_runs WHERE status IN ('running','pausing') AND
                    (inputs->>'max_duration_seconds')::float <= elapsed_seconds +
                       EXTRACT(EPOCH FROM clock_timestamp() - active_since)
            """)
            for run in expired_runs:
                await self._finish(run["id"], "max_duration")
            expired_jobs = await self._rows(
                """SELECT job.id, job.run_id, job.kind, job.ordinal, job.token
                   FROM jobs AS job JOIN search_runs AS run ON run.id = job.run_id
                   WHERE job.status = 'claimed' AND job.lease_until <= clock_timestamp()
                       AND job.attempts >= %s AND run.status IN ('running','pausing')
                   FOR UPDATE OF job""",
                (_MAX_ATTEMPTS,),
            )
            for row in expired_jobs:
                await self._record_result(Job(**row), None, None, "Worker lease expired")
            await self.connection.execute(
                """
                UPDATE jobs SET status = 'queued', token = NULL, lease_until = NULL
                WHERE status = 'claimed' AND lease_until <= clock_timestamp() AND attempts < %s
                """,
                (_MAX_ATTEMPTS,),
            )
            await self._acknowledge_pauses()


def _progress(run: dict[str, Any]) -> SearchProgress:
    progress = SearchProgress(SearchRequest.model_validate(run["inputs"]).limits())
    progress.tested = run["tested"]
    progress.best = run["best"]
    progress.no_improvement = run["no_improvement"]
    return progress
