"""Unit tests for bounded model-worker cycles and failure reporting."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from lab.news.analyzer import FixedSentimentAnalyzer
from lab.news.classification import (
    ClassificationBacklog,
    ClassificationJob,
    CompletionOutcome,
    ModelClassificationWorker,
    bounded_failure_category,
)
from lab.news.sentiment import SentimentClassification, SentimentProbabilities
from lab.worker_health import WorkerHealth

NOW = datetime(2027, 1, 2, 10, 0, tzinfo=UTC)


def _job(index: int) -> ClassificationJob:
    return ClassificationJob(
        id=uuid4(),
        news_id=uuid4(),
        model_version="fixture-model",
        score_mapping_version="v1",
        title=f"Bitcoin story {index}",
        content="BTC",
        attempts=1,
        lease_generation=1,
        lock_owner="fixture-worker",
        lease_expires_at=NOW,
    )


class StubQueue:
    def __init__(
        self,
        jobs: Sequence[ClassificationJob],
        *,
        outcomes: Sequence[CompletionOutcome] = (),
        unclassified: int | None = None,
    ) -> None:
        self._jobs = list(jobs)
        self._outcomes = list(outcomes)
        self._unclassified = len(jobs) if unclassified is None else unclassified
        self.enqueue_limits: list[int] = []
        self.claimed_ids: list[UUID] = []
        self.completed: list[tuple[UUID, SentimentClassification]] = []
        self.failed: list[tuple[UUID, str]] = []

    async def enqueue_pending(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        limit: int,
        now: datetime | None = None,
    ) -> int:
        self.enqueue_limits.append(limit)
        return 0

    async def claim_next(
        self,
        worker_id: str,
        *,
        model_version: str,
        score_mapping_version: str,
        now: datetime | None = None,
    ) -> ClassificationJob | None:
        if not self._jobs:
            return None
        job = self._jobs.pop(0)
        self.claimed_ids.append(job.id)
        return job

    async def complete(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        lease_generation: int,
        classification: SentimentClassification,
        now: datetime | None = None,
    ) -> CompletionOutcome:
        self.completed.append((job_id, classification))
        if self._outcomes:
            return self._outcomes.pop(0)
        self._unclassified -= 1
        return "classified"

    async def fail(
        self,
        job_id: UUID,
        *,
        worker_id: str,
        lease_generation: int,
        category: str,
        now: datetime | None = None,
    ) -> bool:
        self.failed.append((job_id, category))
        return True

    async def backlog(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        now: datetime | None = None,
    ) -> ClassificationBacklog:
        return ClassificationBacklog(
            jobs={
                "queued": len(self._jobs),
                "running": 0,
                "succeeded": len(self.completed),
                "failed": 0,
            },
            unclassified=self._unclassified,
            oldest_ready_seconds=0.0,
            failure_categories={},
        )


@pytest.mark.asyncio
async def test_cycle_consumes_at_most_batch_limit_and_leaves_backlog() -> None:
    jobs = [_job(index) for index in range(3)]
    queue = StubQueue(jobs)
    worker = ModelClassificationWorker(
        queue=queue,
        analyzer=FixedSentimentAnalyzer(model_version="fixture-model"),
        worker_id="worker-a",
        batch_limit=2,
    )

    result = await worker.run_cycle(now=NOW)

    assert queue.enqueue_limits == [2]
    assert len(queue.claimed_ids) == 2
    assert queue.claimed_ids == [jobs[0].id, jobs[1].id]
    assert result.attempted == 2
    assert result.classified == 2
    assert result.backlog.unclassified == 1
    assert result.backlog.jobs["queued"] == 1
    assert all(
        classification.label == "NEUTRAL"
        and classification.model_version == "fixture-model"
        and classification.score_mapping_version == "v1"
        for _, classification in queue.completed
    )


@pytest.mark.asyncio
async def test_unavailable_model_leaves_article_unclassified_and_health_unavailable() -> None:
    job = _job(0)
    queue = StubQueue([job])

    def unavailable(text: str) -> SentimentProbabilities:
        raise OSError("local model assets are unavailable")

    health = WorkerHealth(initialized=True)
    health.database_succeeded()
    worker = ModelClassificationWorker(
        queue=queue,
        analyzer=FixedSentimentAnalyzer(handler=unavailable, model_version="fixture-model"),
        worker_id="worker-a",
        batch_limit=5,
        health=health,
    )

    result = await worker.run_cycle(now=NOW)

    assert queue.completed == []
    assert queue.failed == [(job.id, "model_assets_unavailable")]
    assert result.attempted == 1
    assert result.classified == 0
    assert result.failed == 1
    assert result.failure_categories == ("model_assets_unavailable",)
    assert result.backlog.unclassified == 1
    assert result.as_dict()["failure_categories"] == ["model_assets_unavailable"]
    assert "local model assets" not in repr(result.as_dict())
    assert health.model_failure_category == "model_assets_unavailable"
    assert not health.ready()
    health.model_succeeded()
    assert health.ready()


@pytest.mark.asyncio
async def test_duplicate_and_lease_lost_outcomes_do_not_count_as_new_predictions() -> None:
    jobs = [_job(0), _job(1)]
    queue = StubQueue(jobs, outcomes=["duplicate", "lease_lost"], unclassified=0)
    worker = ModelClassificationWorker(
        queue=queue,
        analyzer=FixedSentimentAnalyzer(model_version="fixture-model"),
        worker_id="worker-a",
        batch_limit=5,
    )

    result = await worker.run_cycle(now=NOW)

    assert result.attempted == 2
    assert result.classified == 0
    assert result.duplicates == 1
    assert result.lease_lost == 1
    assert result.failed == 0


def test_failure_categories_are_bounded_tokens() -> None:
    assert bounded_failure_category("model_assets_unavailable") == "model_assets_unavailable"
    assert bounded_failure_category("Bad Category\nwith detail") == "unexpected_error"
    assert bounded_failure_category("") == "unexpected_error"
