"""Application service for isolated news collection across configured providers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from lab.news.models import require_utc
from lab.news.ports import NewsProvider, NewsStore, SentimentAnalyzer, SentimentStore
from lab.news.sentiment import (
    SentimentClassification,
    SentimentSnapshot,
    build_sentiment_snapshot,
    map_probabilities_v1,
)


def collection_failure_category(error: Exception) -> str:
    """Return a bounded, non-sensitive category for a provider collection failure."""
    if isinstance(error, httpx.TimeoutException):
        return "provider_timeout"
    if isinstance(error, httpx.HTTPStatusError):
        return "provider_http_status"
    if isinstance(error, httpx.HTTPError):
        return "provider_unreachable"
    if isinstance(error, ValueError):
        return "invalid_feed"
    return "unexpected_error"


def sentiment_failure_category(error: Exception) -> str:
    """Return a bounded, non-sensitive category for a classification failure."""
    if isinstance(error, ModuleNotFoundError):
        return "model_runtime_missing"
    if isinstance(error, OSError):
        return "model_assets_unavailable"
    if isinstance(error, ValueError):
        return "invalid_model_output"
    return "unexpected_error"


@dataclass(frozen=True, slots=True)
class NewsCollectionResult:
    """Outcome summary for one provider run."""

    provider: str
    fetched: int
    stored: int
    error: str | None = None
    failure_category: str | None = None


class NewsCollectionService:
    """Collect normalized items from one or more providers with failure isolation."""

    def __init__(
        self,
        *,
        providers: Sequence[NewsProvider],
        store: NewsStore,
    ) -> None:
        self._providers = tuple(providers)
        self._store = store

    async def collect_once(
        self, *, crawl_time: datetime | None = None
    ) -> list[NewsCollectionResult]:
        run_time = crawl_time or datetime.now(UTC)
        results: list[NewsCollectionResult] = []
        for provider in self._providers:
            try:
                items = await provider.fetch(crawl_time=run_time)
                stored = await self._store.save_items(items)
                results.append(
                    NewsCollectionResult(
                        provider=provider.provider_name,
                        fetched=len(items),
                        stored=stored,
                    )
                )
            except Exception as error:
                results.append(
                    NewsCollectionResult(
                        provider=provider.provider_name,
                        fetched=0,
                        stored=0,
                        error=str(error) or error.__class__.__name__,
                        failure_category=collection_failure_category(error),
                    )
                )
        return results


@dataclass(frozen=True, slots=True)
class SentimentBatchResult:
    """Outcome summary for classifying a batch of stored news items."""

    attempted: int
    classified: int
    failed: int
    errors: tuple[str, ...] = ()
    failure_categories: tuple[str, ...] = ()


class SentimentService:
    """Classify stored news items and build point-in-time sentiment snapshots."""

    def __init__(
        self,
        *,
        analyzer: SentimentAnalyzer,
        store: SentimentStore,
    ) -> None:
        self._analyzer = analyzer
        self._store = store

    async def classify_pending(
        self,
        *,
        limit: int = 100,
        now: datetime | None = None,
    ) -> SentimentBatchResult:
        run_time = require_utc(now or datetime.now(UTC), field_name="now")
        pending = await self._store.list_unclassified_items(
            model_version=self._analyzer.model_version,
            score_mapping_version=self._analyzer.score_mapping_version,
            limit=limit,
        )
        classified = 0
        errors: list[str] = []
        categories: list[str] = []
        for item in pending:
            text = f"{item.title}\n{item.content}".strip()
            try:
                probs = self._analyzer.analyze(text)
                label, confidence, score = map_probabilities_v1(probs)
                saved = await self._store.save_classification(
                    SentimentClassification(
                        news_id=item.id,
                        label=label,
                        confidence=confidence,
                        score=score,
                        model_version=self._analyzer.model_version,
                        score_mapping_version=self._analyzer.score_mapping_version,
                        created_at=run_time,
                    )
                )
                if saved:
                    classified += 1
            except Exception as error:
                errors.append(str(error) or error.__class__.__name__)
                categories.append(sentiment_failure_category(error))
        return SentimentBatchResult(
            attempted=len(pending),
            classified=classified,
            failed=len(errors),
            errors=tuple(errors),
            failure_categories=tuple(categories),
        )

    async def compute_as_of_snapshot(
        self,
        *,
        coin: str,
        as_of_time: datetime,
        window_seconds: int = 3600,
        persist: bool = True,
        now: datetime | None = None,
    ) -> SentimentSnapshot:
        as_of_utc = require_utc(as_of_time, field_name="as_of_time")
        created_utc = require_utc(now or datetime.now(UTC), field_name="now")
        eligible = await self._store.list_eligible_classifications(
            coin=coin,
            as_of_time=as_of_utc,
            window_seconds=window_seconds,
            model_version=self._analyzer.model_version,
            score_mapping_version=self._analyzer.score_mapping_version,
        )
        snapshot = build_sentiment_snapshot(
            coin=coin,
            as_of_time=as_of_utc,
            window_seconds=window_seconds,
            model_version=self._analyzer.model_version,
            score_mapping_version=self._analyzer.score_mapping_version,
            classifications=eligible,
            created_at=created_utc,
        )
        if persist:
            await self._store.save_snapshot(snapshot)
        return snapshot
