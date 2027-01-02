"""PostgreSQL leased classification jobs and bounded model-worker execution."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol
from uuid import UUID

import psycopg
from psycopg import AsyncConnection

from lab.news.models import require_utc
from lab.news.ports import SentimentAnalyzer
from lab.news.sentiment import SentimentClassification, map_probabilities_v1
from lab.news.service import sentiment_failure_category
from lab.worker_health import WorkerHealth

CLASSIFICATION_LEASE_SECONDS = 30
CLASSIFICATION_MAX_ATTEMPTS = 3
CLASSIFICATION_RETRY_DELAYS_SECONDS = {1: 5, 2: 30}
CLASSIFICATION_FAILED_RETRY_DELAY_SECONDS = 300
CLASSIFICATION_BATCH_LIMIT = 10
CLASSIFICATION_JOB_STATES = ("queued", "running", "succeeded", "failed")

JobState = Literal["queued", "running", "succeeded", "failed"]
CompletionOutcome = Literal["classified", "duplicate", "lease_lost"]
_CATEGORY_PATTERN = re.compile(r"^[a-z_]{1,32}$")


def bounded_failure_category(category: str) -> str:
    """Keep only bounded lowercase category tokens suitable for storage and labels."""
    return category if _CATEGORY_PATTERN.fullmatch(category) else "unexpected_error"


@dataclass(frozen=True, slots=True)
class ClassificationJob:
    """One claimed article/model/mapping classification unit."""

    id: UUID
    news_id: UUID
    model_version: str
    score_mapping_version: str
    title: str
    content: str
    attempts: int
    lease_generation: int
    lock_owner: str | None
    lease_expires_at: datetime | None


@dataclass(frozen=True, slots=True)
class ClassificationBacklog:
    """Observed classification job and article backlog for one model identity."""

    jobs: Mapping[str, int]
    unclassified: int
    oldest_ready_seconds: float
    failure_categories: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class ModelCycleResult:
    """Bounded outcome report for one model-worker cycle."""

    model_version: str
    score_mapping_version: str
    enqueued: int
    attempted: int
    classified: int
    duplicates: int
    failed: int
    lease_lost: int
    failure_categories: tuple[str, ...]
    backlog: ClassificationBacklog

    def as_dict(self) -> dict[str, object]:
        """Return bounded counts/categories without article text or exception messages."""
        return {
            "model_version": self.model_version,
            "score_mapping_version": self.score_mapping_version,
            "enqueued": self.enqueued,
            "attempted": self.attempted,
            "classified": self.classified,
            "duplicates": self.duplicates,
            "failed": self.failed,
            "lease_lost": self.lease_lost,
            "failure_categories": sorted(set(self.failure_categories)),
            "backlog": {
                "jobs": {
                    state: self.backlog.jobs.get(state, 0) for state in CLASSIFICATION_JOB_STATES
                },
                "unclassified": self.backlog.unclassified,
                "oldest_ready_seconds": self.backlog.oldest_ready_seconds,
                "failure_categories": dict(sorted(self.backlog.failure_categories.items())),
            },
        }


class ClassificationJobQueue(Protocol):
    """Consumer-defined port used by the bounded model worker."""

    async def enqueue_pending(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        limit: int,
        now: datetime | None = None,
    ) -> int: ...

    async def claim_next(
        self,
        worker_id: str,
        *,
        model_version: str,
        score_mapping_version: str,
        now: datetime | None = None,
    ) -> ClassificationJob | None: ...

    async def complete(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        lease_generation: int,
        classification: SentimentClassification,
        now: datetime | None = None,
    ) -> CompletionOutcome: ...

    async def fail(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        lease_generation: int,
        category: str,
        now: datetime | None = None,
    ) -> bool: ...

    async def backlog(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        now: datetime | None = None,
    ) -> ClassificationBacklog: ...


class PostgresClassificationJobQueue:
    """Claim, lease, fence and retry bounded classification jobs in PostgreSQL."""

    def __init__(
        self,
        connection: AsyncConnection,
        *,
        lease_seconds: int = CLASSIFICATION_LEASE_SECONDS,
        max_attempts: int = CLASSIFICATION_MAX_ATTEMPTS,
        retry_delays: Mapping[int, int] = CLASSIFICATION_RETRY_DELAYS_SECONDS,
        failed_retry_delay_seconds: int = CLASSIFICATION_FAILED_RETRY_DELAY_SECONDS,
    ) -> None:
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        if max_attempts <= 0:
            raise ValueError("max_attempts must be positive")
        if failed_retry_delay_seconds < 0:
            raise ValueError("failed_retry_delay_seconds must not be negative")
        self._connection = connection
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts
        self._retry_delays = dict(retry_delays)
        self._failed_retry_delay_seconds = failed_retry_delay_seconds

    async def enqueue_pending(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        limit: int,
        now: datetime | None = None,
    ) -> int:
        if limit <= 0:
            raise ValueError("limit must be positive")
        if not model_version or not score_mapping_version:
            raise ValueError("model_version and score_mapping_version are required")
        observed_at = require_utc(now or datetime.now(UTC), field_name="now")
        async with self._connection.transaction():
            await self._connection.execute(
                """
                UPDATE classification_jobs AS job
                SET state = 'succeeded', lock_owner = NULL, lease_expires_at = NULL,
                    completed_at = %s, last_error = NULL
                WHERE job.state IN ('queued', 'failed')
                  AND job.model_version = %s
                  AND job.score_mapping_version = %s
                  AND EXISTS (
                      SELECT 1 FROM sentiment_results AS result
                      WHERE result.news_id = job.news_id
                        AND result.model_version = job.model_version
                        AND result.score_mapping_version = job.score_mapping_version
                  )
                """,
                (observed_at, model_version, score_mapping_version),
            )
            await self._connection.execute(
                """
                UPDATE classification_jobs
                SET state = 'queued', attempts = 0, run_after = %s,
                    lock_owner = NULL, lease_expires_at = NULL, completed_at = NULL
                WHERE state = 'failed' AND run_after <= %s
                  AND model_version = %s AND score_mapping_version = %s
                """,
                (observed_at, observed_at, model_version, score_mapping_version),
            )
            cursor = await self._connection.execute(
                """
                INSERT INTO classification_jobs (
                    id, news_id, model_version, score_mapping_version, state, run_after,
                    created_at
                )
                SELECT gen_random_uuid(), item.id, %s, %s, 'queued', %s, %s
                FROM news_items AS item
                LEFT JOIN sentiment_results AS result
                  ON result.news_id = item.id
                 AND result.model_version = %s
                 AND result.score_mapping_version = %s
                LEFT JOIN classification_jobs AS job
                  ON job.news_id = item.id
                 AND job.model_version = %s
                 AND job.score_mapping_version = %s
                WHERE result.news_id IS NULL AND job.id IS NULL
                ORDER BY item.published_at ASC, item.url ASC, item.id ASC
                LIMIT %s
                ON CONFLICT (news_id, model_version, score_mapping_version) DO NOTHING
                RETURNING id
                """,
                (
                    model_version,
                    score_mapping_version,
                    observed_at,
                    observed_at,
                    model_version,
                    score_mapping_version,
                    model_version,
                    score_mapping_version,
                    limit,
                ),
            )
            return len(await cursor.fetchall())

    async def claim_next(
        self,
        worker_id: str,
        *,
        model_version: str,
        score_mapping_version: str,
        now: datetime | None = None,
    ) -> ClassificationJob | None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1 to 128 characters")
        if not model_version or not score_mapping_version:
            raise ValueError("model_version and score_mapping_version are required")
        observed_at = require_utc(now or datetime.now(UTC), field_name="now")
        async with self._connection.transaction():
            await self._reclaim_expired(
                observed_at,
                model_version=model_version,
                score_mapping_version=score_mapping_version,
            )
            cursor = await self._connection.execute(
                """
                SELECT job.id, job.news_id, job.model_version, job.score_mapping_version,
                       item.title, item.content, job.attempts, job.lease_generation
                FROM classification_jobs AS job
                JOIN news_items AS item ON item.id = job.news_id
                WHERE job.state = 'queued'
                  AND job.run_after <= %s
                  AND job.model_version = %s
                  AND job.score_mapping_version = %s
                ORDER BY job.run_after ASC, job.created_at ASC, job.id ASC
                FOR UPDATE OF job SKIP LOCKED
                LIMIT 1
                """,
                (observed_at, model_version, score_mapping_version),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            lease_expires_at = observed_at + timedelta(seconds=self._lease_seconds)
            cursor = await self._connection.execute(
                """
                UPDATE classification_jobs
                SET state = 'running', attempts = attempts + 1, lock_owner = %s,
                    lease_expires_at = %s, lease_generation = lease_generation + 1,
                    started_at = %s, completed_at = NULL, last_error = NULL
                WHERE id = %s
                RETURNING attempts, lease_generation
                """,
                (worker_id, lease_expires_at, observed_at, row[0]),
            )
            updated = await cursor.fetchone()
            assert updated is not None
            return ClassificationJob(
                id=row[0],
                news_id=row[1],
                model_version=row[2],
                score_mapping_version=row[3],
                title=row[4],
                content=row[5],
                attempts=updated[0],
                lease_generation=updated[1],
                lock_owner=worker_id,
                lease_expires_at=lease_expires_at,
            )

    async def complete(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        lease_generation: int,
        classification: SentimentClassification,
        now: datetime | None = None,
    ) -> CompletionOutcome:
        observed_at = require_utc(now or datetime.now(UTC), field_name="now")
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT news_id, model_version, score_mapping_version
                FROM classification_jobs
                WHERE id = %s AND state = 'running' AND lock_owner = %s
                  AND lease_generation = %s AND lease_expires_at > %s
                FOR UPDATE
                """,
                (job_id, worker_id, lease_generation, observed_at),
            )
            job = await cursor.fetchone()
            if job is None:
                return "lease_lost"
            news_id, model_version, score_mapping_version = job
            if (
                classification.news_id != news_id
                or classification.model_version != model_version
                or classification.score_mapping_version != score_mapping_version
            ):
                raise ValueError("classification identity does not match claimed job")
            cursor = await self._connection.execute(
                """
                INSERT INTO sentiment_results (
                    news_id, label, score, confidence,
                    model_version, score_mapping_version, created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (news_id, model_version, score_mapping_version) DO NOTHING
                RETURNING news_id
                """,
                (
                    classification.news_id,
                    classification.label,
                    classification.score,
                    classification.confidence,
                    classification.model_version,
                    classification.score_mapping_version,
                    classification.created_at,
                ),
            )
            stored = await cursor.fetchone() is not None
            await self._connection.execute(
                """
                UPDATE classification_jobs
                SET state = 'succeeded', lock_owner = NULL, lease_expires_at = NULL,
                    completed_at = %s, last_error = NULL
                WHERE id = %s
                """,
                (observed_at, job_id),
            )
            return "classified" if stored else "duplicate"

    async def fail(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        lease_generation: int,
        category: str,
        now: datetime | None = None,
    ) -> bool:
        observed_at = require_utc(now or datetime.now(UTC), field_name="now")
        bounded_category = bounded_failure_category(category)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT attempts FROM classification_jobs
                WHERE id = %s AND state = 'running' AND lock_owner = %s
                  AND lease_generation = %s AND lease_expires_at > %s
                FOR UPDATE
                """,
                (job_id, worker_id, lease_generation, observed_at),
            )
            row = await cursor.fetchone()
            if row is None:
                return False
            attempts = row[0]
            if attempts >= self._max_attempts:
                await self._connection.execute(
                    """
                    UPDATE classification_jobs
                    SET state = 'failed', lock_owner = NULL, lease_expires_at = NULL,
                        last_error = %s, completed_at = %s, run_after = %s
                    WHERE id = %s
                    """,
                    (
                        bounded_category,
                        observed_at,
                        observed_at + timedelta(seconds=self._failed_retry_delay_seconds),
                        job_id,
                    ),
                )
            else:
                delay = self._retry_delays.get(attempts, self._failed_retry_delay_seconds)
                await self._connection.execute(
                    """
                    UPDATE classification_jobs
                    SET state = 'queued', run_after = %s, lock_owner = NULL,
                        lease_expires_at = NULL, last_error = %s
                    WHERE id = %s
                    """,
                    (observed_at + timedelta(seconds=delay), bounded_category, job_id),
                )
            return True

    async def backlog(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        now: datetime | None = None,
    ) -> ClassificationBacklog:
        if not model_version or not score_mapping_version:
            raise ValueError("model_version and score_mapping_version are required")
        observed_at = require_utc(now or datetime.now(UTC), field_name="now")
        async with self._connection.transaction():
            await self._connection.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
            )
            cursor = await self._connection.execute(
                """
                SELECT state, count(*)
                FROM classification_jobs
                WHERE model_version = %s AND score_mapping_version = %s
                GROUP BY state
                """,
                (model_version, score_mapping_version),
            )
            jobs = {state: 0 for state in CLASSIFICATION_JOB_STATES}
            for state, count in await cursor.fetchall():
                jobs[state] = int(count)
            cursor = await self._connection.execute(
                """
                SELECT count(*)
                FROM news_items AS item
                LEFT JOIN sentiment_results AS result
                  ON result.news_id = item.id
                 AND result.model_version = %s
                 AND result.score_mapping_version = %s
                WHERE result.news_id IS NULL
                """,
                (model_version, score_mapping_version),
            )
            unclassified_row = await cursor.fetchone()
            assert unclassified_row is not None
            cursor = await self._connection.execute(
                """
                SELECT COALESCE(
                    GREATEST(0, EXTRACT(EPOCH FROM (%s - min(created_at)))), 0
                )
                FROM classification_jobs
                WHERE state = 'queued' AND run_after <= %s
                  AND model_version = %s AND score_mapping_version = %s
                """,
                (observed_at, observed_at, model_version, score_mapping_version),
            )
            oldest_row = await cursor.fetchone()
            assert oldest_row is not None
            cursor = await self._connection.execute(
                """
                SELECT last_error, count(*)
                FROM classification_jobs
                WHERE state IN ('queued', 'failed') AND last_error IS NOT NULL
                  AND model_version = %s AND score_mapping_version = %s
                GROUP BY last_error
                """,
                (model_version, score_mapping_version),
            )
            failure_categories = {
                str(category): int(count) for category, count in await cursor.fetchall()
            }
        return ClassificationBacklog(
            jobs=jobs,
            unclassified=int(unclassified_row[0]),
            oldest_ready_seconds=float(oldest_row[0]),
            failure_categories=failure_categories,
        )

    async def _reclaim_expired(
        self,
        observed_at: datetime,
        *,
        model_version: str,
        score_mapping_version: str,
    ) -> None:
        cursor = await self._connection.execute(
            """
            SELECT id, attempts FROM classification_jobs
            WHERE state = 'running' AND lease_expires_at <= %s
              AND model_version = %s AND score_mapping_version = %s
            ORDER BY lease_expires_at ASC, id ASC
            FOR UPDATE SKIP LOCKED
            """,
            (observed_at, model_version, score_mapping_version),
        )
        for job_id, attempts in await cursor.fetchall():
            if attempts >= self._max_attempts:
                await self._connection.execute(
                    """
                    UPDATE classification_jobs
                    SET state = 'failed', lock_owner = NULL, lease_expires_at = NULL,
                        last_error = 'lease_expired', completed_at = %s, run_after = %s
                    WHERE id = %s
                    """,
                    (
                        observed_at,
                        observed_at + timedelta(seconds=self._failed_retry_delay_seconds),
                        job_id,
                    ),
                )
            else:
                await self._connection.execute(
                    """
                    UPDATE classification_jobs
                    SET state = 'queued', run_after = %s, lock_owner = NULL,
                        lease_expires_at = NULL, last_error = 'lease_expired'
                    WHERE id = %s
                    """,
                    (observed_at, job_id),
                )


class ModelClassificationWorker:
    """Consume one bounded batch of leased classification jobs at a time."""

    def __init__(
        self,
        *,
        queue: ClassificationJobQueue,
        analyzer: SentimentAnalyzer,
        worker_id: str,
        batch_limit: int = CLASSIFICATION_BATCH_LIMIT,
        health: WorkerHealth | None = None,
    ) -> None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1 to 128 characters")
        if batch_limit <= 0:
            raise ValueError("batch_limit must be positive")
        self._queue = queue
        self._analyzer = analyzer
        self._worker_id = worker_id
        self._batch_limit = batch_limit
        self._health = health

    async def run_cycle(self, *, now: datetime | None = None) -> ModelCycleResult:
        fixed_now = None if now is None else require_utc(now, field_name="now")

        def current_time() -> datetime:
            return fixed_now if fixed_now is not None else datetime.now(UTC)

        cycle_time = current_time()
        enqueued = await self._queue.enqueue_pending(
            model_version=self._analyzer.model_version,
            score_mapping_version=self._analyzer.score_mapping_version,
            limit=self._batch_limit,
            now=cycle_time,
        )
        attempted = classified = duplicates = failed = lease_lost = 0
        categories: list[str] = []
        for _ in range(self._batch_limit):
            job = await self._queue.claim_next(
                self._worker_id,
                model_version=self._analyzer.model_version,
                score_mapping_version=self._analyzer.score_mapping_version,
                now=current_time(),
            )
            if job is None:
                break
            attempted += 1
            try:
                text = f"{job.title}\n{job.content}".strip()
                probabilities = await asyncio.to_thread(self._analyzer.analyze, text)
                label, confidence, score = map_probabilities_v1(probabilities)
                classification = SentimentClassification(
                    news_id=job.news_id,
                    label=label,
                    confidence=confidence,
                    score=score,
                    model_version=self._analyzer.model_version,
                    score_mapping_version=self._analyzer.score_mapping_version,
                    created_at=current_time(),
                )
            except Exception as error:
                if isinstance(error, psycopg.Error):
                    raise
                failed += 1
                category = sentiment_failure_category(error)
                categories.append(category)
                await self._queue.fail(
                    job.id,
                    worker_id=self._worker_id,
                    lease_generation=job.lease_generation,
                    category=category,
                    now=current_time(),
                )
                continue
            outcome = await self._queue.complete(
                job.id,
                worker_id=self._worker_id,
                lease_generation=job.lease_generation,
                classification=classification,
                now=current_time(),
            )
            if outcome == "classified":
                classified += 1
            elif outcome == "duplicate":
                duplicates += 1
            else:
                lease_lost += 1
        backlog = await self._queue.backlog(
            model_version=self._analyzer.model_version,
            score_mapping_version=self._analyzer.score_mapping_version,
            now=current_time(),
        )
        if self._health is not None:
            if failed:
                self._health.model_failed(categories[-1])
            elif attempted and not lease_lost:
                self._health.model_succeeded()
        return ModelCycleResult(
            model_version=self._analyzer.model_version,
            score_mapping_version=self._analyzer.score_mapping_version,
            enqueued=enqueued,
            attempted=attempted,
            classified=classified,
            duplicates=duplicates,
            failed=failed,
            lease_lost=lease_lost,
            failure_categories=tuple(categories),
            backlog=backlog,
        )
