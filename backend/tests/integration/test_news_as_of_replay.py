"""As-of and analyzer substitution against a disposable PostgreSQL database."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from psycopg import AsyncConnection

from lab.news import (
    AsOfSentimentSource,
    FixedSentimentAnalyzer,
    NewsRepository,
    NormalizedNewsItem,
    SentimentClassification,
    SentimentProbabilities,
    SentimentRepository,
    SentimentService,
    deterministic_news_id,
)

T = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)


def _item(name: str, published: datetime, crawled: datetime) -> NormalizedNewsItem:
    url = f"https://example.invalid/issue63/{name}"
    return NormalizedNewsItem(
        id=deterministic_news_id("SEC", url),
        source="SEC",
        url=url,
        title=f"Bitcoin {name}",
        content="BTC",
        published_at=published,
        crawl_time=crawled,
        related_coins=("BTCUSDT",),
    )


@pytest.mark.asyncio
async def test_as_of_bounds_late_crawl_hash_and_analyzer_substitution() -> None:
    earlier = T - timedelta(hours=1)
    items = [
        _item("lower-exclusive", earlier, earlier),
        _item("inside", earlier + timedelta(microseconds=1), T),
        _item("upper-inclusive", T, T),
        _item("future", T + timedelta(microseconds=1), T),
        _item("late", T - timedelta(minutes=5), T + timedelta(seconds=1)),
    ]
    analyzer_a = FixedSentimentAnalyzer(
        model_version="offline-fixture-a",
        default=SentimentProbabilities(positive=0.8, neutral=0.1, negative=0.1),
    )
    analyzer_b = FixedSentimentAnalyzer(
        model_version="offline-fixture-b",
        default=SentimentProbabilities(positive=0.1, neutral=0.1, negative=0.8),
    )
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        news = NewsRepository(connection)
        sentiment = SentimentRepository(connection)
        assert await news.save_items(items) == 5
        a = SentimentService(analyzer=analyzer_a, store=sentiment)
        assert (await a.classify_pending(limit=10, now=T)).classified == 5
        first = await a.compute_as_of_snapshot(
            coin="BTCUSDT", as_of_time=T, window_seconds=3600, persist=False, now=T
        )
        replay = await a.compute_as_of_snapshot(
            coin="BTCUSDT",
            as_of_time=T,
            window_seconds=3600,
            persist=False,
            now=T + timedelta(minutes=1),
        )
        assert first.item_count == replay.item_count == 2
        assert first.input_hash == replay.input_hash
        assert first.label == "POSITIVE"
        assert (
            await news.save_items(
                [_item("new-eligible", T - timedelta(minutes=10), T - timedelta(minutes=1))]
            )
            == 1
        )
        assert (await a.classify_pending(limit=10, now=T)).classified == 1
        changed = await a.compute_as_of_snapshot(
            coin="BTCUSDT", as_of_time=T, window_seconds=3600, persist=False, now=T
        )
        assert changed.item_count == 3
        assert changed.input_hash != first.input_hash
        b = SentimentService(analyzer=analyzer_b, store=sentiment)
        assert (await b.classify_pending(limit=10, now=T)).classified == 6
        substituted = await b.compute_as_of_snapshot(
            coin="BTCUSDT", as_of_time=T, window_seconds=3600, persist=False, now=T
        )
        assert substituted.item_count == 3
        assert substituted.label == "NEGATIVE"
        assert substituted.input_hash != changed.input_hash
        assert (
            await a.compute_as_of_snapshot(
                coin="BTCUSDT", as_of_time=T, window_seconds=3600, persist=False, now=T
            )
        ).input_hash == changed.input_hash
        await connection.rollback()


@pytest.mark.asyncio
async def test_late_classification_is_excluded_from_as_of_input_and_not_replaced_by_neutral() -> (
    None
):
    eligible = _item("eligible-late-class", T - timedelta(minutes=30), T - timedelta(minutes=20))
    late_classified = _item("classified-late", T - timedelta(minutes=10), T - timedelta(minutes=5))
    future_published = _item(
        "future-publication", T + timedelta(minutes=1), T - timedelta(minutes=5)
    )
    late_crawl = _item("late-crawl", T - timedelta(minutes=10), T + timedelta(minutes=1))
    model_version = "offline-late-classification"
    mapping_version = "v1"
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        news = NewsRepository(connection)
        sentiment = SentimentRepository(connection)
        assert await news.save_items([eligible, late_classified, future_published, late_crawl]) == 4
        for item, created_at in (
            (eligible, T - timedelta(minutes=1)),
            (late_classified, T + timedelta(minutes=1)),
            (future_published, T - timedelta(minutes=1)),
            (late_crawl, T - timedelta(minutes=1)),
        ):
            assert await sentiment.save_classification(
                SentimentClassification(
                    news_id=item.id,
                    label="POSITIVE",
                    confidence=0.9,
                    score=0.8,
                    model_version=model_version,
                    score_mapping_version=mapping_version,
                    created_at=created_at,
                )
            )
        eligible_rows = await sentiment.list_eligible_classifications(
            coin="BTCUSDT",
            as_of_time=T,
            window_seconds=3600,
            model_version=model_version,
            score_mapping_version=mapping_version,
        )
        assert [row.news_id for row in eligible_rows] == [eligible.id]
        records = await sentiment.list_sentiment_records(
            coin="BTCUSDT",
            start=T - timedelta(minutes=1),
            end=T,
            window_seconds=3600,
            model_version=model_version,
            score_mapping_version=mapping_version,
        )
        source = AsOfSentimentSource(
            records=tuple(records),
            coin="BTCUSDT",
            window_seconds=3600,
            model_version=model_version,
            score_mapping_version=mapping_version,
        )
        resolved = source.resolve(T)
        assert resolved.available is True
        assert resolved.item_count == 1
        assert resolved.score == pytest.approx(0.8)
        assert resolved.input_hash

        unavailable = AsOfSentimentSource(
            records=tuple(
                record for record in records if record.classification.news_id != eligible.id
            ),
            coin="BTCUSDT",
            window_seconds=3600,
            model_version=model_version,
            score_mapping_version=mapping_version,
        ).resolve(T)
        assert unavailable.available is False
        assert unavailable.score is None
        assert unavailable.unavailable_reason == "no_eligible_classified_input"
        await connection.rollback()
