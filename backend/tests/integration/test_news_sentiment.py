"""PostgreSQL integration tests for sentiment inference, snapshots, and provenance."""

from __future__ import annotations

import os
from datetime import UTC, datetime

import pytest
from psycopg import AsyncConnection

from lab.news import (
    FixedSentimentAnalyzer,
    NewsRepository,
    NormalizedNewsItem,
    SentimentProbabilities,
    SentimentRepository,
    SentimentService,
    deterministic_news_id,
)


def _make_item(
    *,
    suffix: str,
    title: str,
    published_at: datetime,
    crawl_time: datetime,
    related_coins: tuple[str, ...] = ("BTCUSDT",),
) -> NormalizedNewsItem:
    url = f"https://example.invalid/sentiment/{suffix}"
    source = "Synthetic SEC Sentiment"
    return NormalizedNewsItem(
        id=deterministic_news_id(source, url),
        source=source,
        url=url,
        title=title,
        content=f"Body for {title}",
        published_at=published_at,
        crawl_time=crawl_time,
        related_coins=related_coins,
    )


@pytest.mark.asyncio
async def test_classify_pending_persists_and_isolates_failures() -> None:
    now = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    ok_item = _make_item(
        suffix="ok",
        title="Bitcoin custody approval",
        published_at=datetime(2026, 12, 14, 9, 30, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 9, 35, tzinfo=UTC),
    )
    bad_item = _make_item(
        suffix="bad",
        title="Model crash item",
        published_at=datetime(2026, 12, 14, 9, 40, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 9, 45, tzinfo=UTC),
    )

    def handler(text: str) -> SentimentProbabilities:
        if "Model crash item" in text:
            raise RuntimeError("boom")
        return SentimentProbabilities(positive=0.9, neutral=0.05, negative=0.05)

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        news_repo = NewsRepository(connection)
        sentiment_repo = SentimentRepository(connection)
        assert await news_repo.save_items([ok_item, bad_item]) == 2

        service = SentimentService(
            analyzer=FixedSentimentAnalyzer(handler=handler),
            store=sentiment_repo,
        )
        batch = await service.classify_pending(now=now)
        assert batch.attempted >= 2
        assert batch.classified == 1
        assert batch.failed == 1

        cursor = await connection.execute(
            "SELECT label, confidence, score FROM sentiment_results WHERE news_id = %s",
            (ok_item.id,),
        )
        assert await cursor.fetchone() == ("POSITIVE", 0.9, pytest.approx(0.85))

        missing_cursor = await connection.execute(
            "SELECT 1 FROM sentiment_results WHERE news_id = %s",
            (bad_item.id,),
        )
        assert await missing_cursor.fetchone() is None

        await connection.rollback()


@pytest.mark.asyncio
async def test_as_of_snapshot_enforces_point_in_time_and_provenance() -> None:
    decision_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    eligible = _make_item(
        suffix="eligible",
        title="Bitcoin ETF flows",
        published_at=datetime(2026, 12, 14, 9, 30, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 9, 35, tzinfo=UTC),
    )
    future_published = _make_item(
        suffix="future",
        title="Future Bitcoin headline",
        published_at=datetime(2026, 12, 14, 10, 1, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 10, 2, tzinfo=UTC),
    )
    post_decision_crawl = _make_item(
        suffix="late-crawl",
        title="Post-decision crawled Bitcoin headline",
        published_at=datetime(2026, 12, 14, 9, 45, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 10, 5, tzinfo=UTC),
    )
    outside_window = _make_item(
        suffix="old",
        title="Old Bitcoin headline",
        published_at=datetime(2026, 12, 14, 8, 30, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 9, 50, tzinfo=UTC),
    )

    analyzer = FixedSentimentAnalyzer(
        default=SentimentProbabilities(positive=0.8, neutral=0.1, negative=0.1)
    )

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        news_repo = NewsRepository(connection)
        sentiment_repo = SentimentRepository(connection)
        await news_repo.save_items(
            [eligible, future_published, post_decision_crawl, outside_window]
        )

        service = SentimentService(analyzer=analyzer, store=sentiment_repo)
        batch = await service.classify_pending(now=decision_time)
        assert batch.classified == 4

        snap_btc = await service.compute_as_of_snapshot(
            coin="BTCUSDT",
            as_of_time=decision_time,
            window_seconds=3600,
            now=decision_time,
        )
        assert snap_btc.item_count == 1
        assert snap_btc.label == "POSITIVE"
        assert snap_btc.score == pytest.approx(0.7)

        snap_btc_repeat = await service.compute_as_of_snapshot(
            coin="BTCUSDT",
            as_of_time=decision_time,
            window_seconds=3600,
            persist=False,
            now=decision_time,
        )
        assert snap_btc_repeat.input_hash == snap_btc.input_hash

        snap_eth_empty = await service.compute_as_of_snapshot(
            coin="ETHUSDT",
            as_of_time=decision_time,
            window_seconds=3600,
            now=decision_time,
        )
        assert snap_eth_empty.item_count == 0
        assert snap_eth_empty.label == "NEUTRAL"
        assert snap_eth_empty.score == 0.0
        assert snap_eth_empty.input_hash != snap_btc.input_hash

        await connection.rollback()
