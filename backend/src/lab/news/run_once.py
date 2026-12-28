"""One-shot operator pass: one bounded collection then one bounded pending classification batch."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

import psycopg
from psycopg import AsyncConnection

from lab.config import ConfigurationError, database_url
from lab.news.analyzer import FinBertSentimentAnalyzer
from lab.news.persistence import NewsRepository, SentimentRepository
from lab.news.ports import NewsProvider, NewsStore, SentimentAnalyzer, SentimentStore
from lab.news.rss import create_default_news_providers
from lab.news.service import (
    NewsCollectionResult,
    NewsCollectionService,
    SentimentBatchResult,
    SentimentService,
)
from lab.observability import configure_logging

MAX_PENDING_BATCH = 100
PassStatus = Literal["collected", "partial", "empty", "failed"]


@dataclass(frozen=True, slots=True)
class NewsPassResult:
    """Outcome summary of one pass over the approved feeds and pending articles."""

    crawl_time: datetime
    collection: tuple[NewsCollectionResult, ...]
    sentiment: SentimentBatchResult

    @property
    def fetched(self) -> int:
        return sum(result.fetched for result in self.collection)

    @property
    def stored(self) -> int:
        return sum(result.stored for result in self.collection)

    @property
    def classified(self) -> int:
        return self.sentiment.classified

    @property
    def unclassified(self) -> int:
        """Attempted articles left without a stored classification by this pass."""
        return self.sentiment.failed

    @property
    def status(self) -> PassStatus:
        failed = [result for result in self.collection if result.error is not None]
        if not failed:
            return "collected" if self.fetched else "empty"
        if len(failed) == len(self.collection):
            return "failed"
        return "partial"

    @property
    def succeeded(self) -> bool:
        return self.status in {"collected", "empty"} and self.sentiment.failed == 0

    def to_report(self) -> dict[str, object]:
        """Return bounded counts and categories only; never article text or raw errors."""
        return {
            "crawl_time": self.crawl_time.isoformat(),
            "status": self.status,
            "fetched": self.fetched,
            "stored": self.stored,
            "attempted": self.sentiment.attempted,
            "classified": self.classified,
            "unclassified": self.unclassified,
            "providers": [
                {
                    "provider": result.provider,
                    "fetched": result.fetched,
                    "stored": result.stored,
                    "failure_category": result.failure_category,
                }
                for result in self.collection
            ],
            "sentiment_failure_categories": sorted(set(self.sentiment.failure_categories)),
        }


async def run_pass(
    *,
    providers: Sequence[NewsProvider],
    news_store: NewsStore,
    analyzer: SentimentAnalyzer,
    sentiment_store: SentimentStore,
    crawl_time: datetime | None = None,
    now: datetime | None = None,
    limit: int = MAX_PENDING_BATCH,
) -> NewsPassResult:
    """Collect once from every provider, then classify at most one bounded pending batch."""
    if not 0 < limit <= MAX_PENDING_BATCH:
        raise ValueError(f"limit must be between 1 and {MAX_PENDING_BATCH}")
    run_time = crawl_time or datetime.now(UTC)
    collection = await NewsCollectionService(
        providers=providers,
        store=news_store,
    ).collect_once(crawl_time=run_time)
    sentiment = await SentimentService(
        analyzer=analyzer,
        store=sentiment_store,
    ).classify_pending(limit=limit, now=now or run_time)
    return NewsPassResult(
        crawl_time=run_time,
        collection=tuple(collection),
        sentiment=sentiment,
    )


async def execute_pass(
    *,
    dsn: str,
    providers: Sequence[NewsProvider],
    analyzer: SentimentAnalyzer,
    crawl_time: datetime | None = None,
    limit: int = MAX_PENDING_BATCH,
) -> NewsPassResult:
    """Run one pass against PostgreSQL with autocommit so collection commits before inference."""
    async with await AsyncConnection.connect(dsn, connect_timeout=2, autocommit=True) as connection:
        return await run_pass(
            providers=providers,
            news_store=NewsRepository(connection),
            analyzer=analyzer,
            sentiment_store=SentimentRepository(connection),
            crawl_time=crawl_time,
            limit=limit,
        )


def create_operator_analyzer() -> SentimentAnalyzer:
    """Return the pinned local model adapter; deterministic stubs stay in tests only."""
    return FinBertSentimentAnalyzer()


def _run(
    *, dsn: str, providers: Sequence[NewsProvider], analyzer: SentimentAnalyzer
) -> NewsPassResult:
    # psycopg async needs a selector loop on Windows, like the worker entrypoint.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        return runner.run(execute_pass(dsn=dsn, providers=providers, analyzer=analyzer))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    configure_logging()
    try:
        result = _run(
            dsn=database_url(),
            providers=create_default_news_providers(),
            analyzer=create_operator_analyzer(),
        )
    except ConfigurationError as error:
        print(f"news pass failed: {error}", file=sys.stderr)
        return 1
    except psycopg.Error as error:
        print(f"news pass failed ({type(error).__name__})", file=sys.stderr)
        return 1
    print(json.dumps(result.to_report(), sort_keys=True))
    return 0 if result.succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
