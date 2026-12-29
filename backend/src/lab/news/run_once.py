"""Separately invoked, bounded collection and local-classification pass."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from psycopg import AsyncConnection

from lab.config import database_url
from lab.news.analyzer import FinBertSentimentAnalyzer
from lab.news.persistence import NewsRepository, SentimentRepository
from lab.news.ports import NewsProvider, NewsStore, SentimentAnalyzer, SentimentStore
from lab.news.rss import DEFAULT_RSS_USER_AGENT, SecRssNewsProvider
from lab.news.service import (
    NewsCollectionResult,
    NewsCollectionService,
    SentimentBatchResult,
    SentimentService,
)

PassStatus = Literal["completed", "empty", "partial", "failed"]


@dataclass(frozen=True, slots=True)
class OnePassResult:
    collection: tuple[NewsCollectionResult, ...]
    classification: SentimentBatchResult
    status: PassStatus

    @property
    def unclassified(self) -> int:
        """Attempted items without a newly saved result (not the whole backlog)."""
        return self.classification.attempted - self.classification.classified

    def as_dict(self) -> dict[str, object]:
        """Return bounded counts/categories, never provider/model exception messages."""
        return {
            "status": self.status,
            "collection": [
                {
                    "provider": item.provider,
                    "fetched": item.fetched,
                    "stored": item.stored,
                    "status": "error"
                    if item.error is not None
                    else ("empty" if item.fetched == 0 else "completed"),
                    "failure_category": item.failure_category,
                }
                for item in self.collection
            ],
            "classification": {
                "attempted": self.classification.attempted,
                "classified": self.classification.classified,
                "unclassified": self.unclassified,
                "failed": self.classification.failed,
                "failure_categories": sorted(set(self.classification.failure_categories)),
            },
        }


async def run_once(
    *,
    providers: Sequence[NewsProvider],
    news_store: NewsStore,
    sentiment_store: SentimentStore,
    analyzer: SentimentAnalyzer,
    now: datetime | None = None,
) -> OnePassResult:
    """Commit one provider fetch per source, then classify at most 100 pending items."""
    run_time = now or datetime.now(UTC)
    collection = tuple(
        await NewsCollectionService(providers=providers, store=news_store).collect_once(
            crawl_time=run_time
        )
    )
    classification = await SentimentService(
        analyzer=analyzer, store=sentiment_store
    ).classify_pending(limit=100, now=run_time)
    failures = sum(item.error is not None for item in collection) + classification.failed
    activity = sum(item.fetched for item in collection) + classification.attempted
    status: PassStatus
    if failures:
        status = "partial" if activity else "failed"
    else:
        status = "completed" if activity else "empty"
    return OnePassResult(collection=collection, classification=classification, status=status)


async def _invoke() -> OnePassResult:
    async with await AsyncConnection.connect(
        database_url(), connect_timeout=2, autocommit=True
    ) as connection:
        return await run_once(
            providers=[SecRssNewsProvider(user_agent=DEFAULT_RSS_USER_AGENT)],
            news_store=NewsRepository(connection),
            sentiment_store=SentimentRepository(connection),
            analyzer=FinBertSentimentAnalyzer(local_files_only=True),
        )


def main() -> int:
    try:
        result = asyncio.run(_invoke())
    except Exception:
        print(json.dumps({"status": "failed", "category": "setup_or_storage_error"}))
        return 1
    print(json.dumps(result.as_dict()))
    return 1 if result.status in ("partial", "failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
