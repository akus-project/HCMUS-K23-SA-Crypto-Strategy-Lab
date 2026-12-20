"""Stored news and sentiment reads through the HTTP boundary and PostgreSQL."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from psycopg import AsyncConnection

from lab import api
from lab.news import NewsRepository, NormalizedNewsItem, SentimentRepository
from lab.news.sentiment import (
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    SentimentClassification,
)


@pytest.mark.asyncio
async def test_news_reads_preserve_window_counts_order_and_nullable_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2050, 1, 1, 12, tzinfo=UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz: object = None) -> datetime:
            return now

    monkeypatch.setattr(api, "datetime", Clock)
    items = [
        NormalizedNewsItem(
            id=uuid4(),
            source="HTTP integration fixture",
            url=f"https://example.invalid/news-api/{uuid4()}/{suffix}",
            title=suffix,
            content=f"Stored summary for {suffix}",
            published_at=now + timedelta(minutes=published),
            crawl_time=now + timedelta(minutes=crawled),
            related_coins=(coin,),
        )
        for suffix, published, crawled, coin in (
            ("positive", -10, -5, "BTCUSDT"),
            ("negative", -20, -4, "BTCUSDT"),
            ("unclassified", -30, -3, "BTCUSDT"),
            ("lower boundary", -60, -1, "BTCUSDT"),
            ("future publication", 1, -1, "BTCUSDT"),
            ("late crawl", -1, 1, "BTCUSDT"),
            ("other coin", -2, -1, "ETHUSDT"),
        )
    ]
    try:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            await NewsRepository(connection).save_items(items)
            sentiment = SentimentRepository(connection)
            for item, label, score in (
                (items[0], "POSITIVE", 0.6),
                (items[1], "NEGATIVE", -0.4),
            ):
                await sentiment.save_classification(
                    SentimentClassification(
                        news_id=item.id,
                        label=label,
                        score=score,
                        confidence=0.8,
                        model_version=FINBERT_MODEL_VERSION,
                        score_mapping_version=SCORE_MAPPING_VERSION,
                        created_at=now,
                    )
                )
            await sentiment.save_classification(
                SentimentClassification(
                    news_id=items[2].id,
                    label="NEUTRAL",
                    score=0,
                    confidence=0.9,
                    model_version="other-model",
                    score_mapping_version=SCORE_MAPPING_VERSION,
                    created_at=now,
                )
            )
        transport = httpx.ASGITransport(app=api.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/news", params={"limit": 1})
            assert response.status_code == 200
            limited = response.json()
            assert limited["total_count"] == 3
            assert limited["unclassified_count"] == 1
            assert limited["last_crawl_time"] == items[2].crawl_time.isoformat().replace(
                "+00:00", "Z"
            )
            assert [item["id"] for item in limited["items"]] == [str(items[0].id)]
            response = await client.get("/api/news")
            assert response.status_code == 200
            articles = response.json()["items"]
            assert [item["id"] for item in articles] == [str(item.id) for item in items[:3]]
            assert articles[0]["sentiment"]["score"] == pytest.approx(0.6)
            assert articles[0]["sentiment"]["confidence"] == pytest.approx(0.8)
            assert articles[2]["sentiment"] is None

            response = await client.get("/api/news", params={"window": 1800})
            assert response.status_code == 200
            assert response.json()["window_seconds"] == 1800
            assert response.json()["total_count"] == 2

            response = await client.get("/api/sentiment")
            assert response.status_code == 200
            snapshot = response.json()
            assert snapshot["item_count"] == 2
            assert snapshot["score"] == pytest.approx(0.1)
            assert snapshot["model_version"] == FINBERT_MODEL_VERSION
            assert len(snapshot["input_hash"]) == 64
            response = await client.get("/api/sentiment/distribution")
            assert response.status_code == 200
            distribution = response.json()
            assert distribution["item_count"] == 2
            assert distribution["positive_pct"] == 50
            assert distribution["negative_pct"] == 50
            assert distribution["neutral_count"] == 0

            response = await client.get("/api/sentiment", params={"window": 60})
            assert response.status_code == 200
            empty = response.json()
            assert empty["item_count"] == 0
            assert empty["label"] == "NEUTRAL"
            assert empty["score"] == 0
            assert empty["distribution"]["positive_pct"] == 0
            response = await client.get("/api/sentiment", params={"window": 10**20})
            assert response.status_code == 400
    finally:
        async with await AsyncConnection.connect(
            os.environ["MIGRATION_DATABASE_URL"]
        ) as connection:
            await connection.execute(
                "DELETE FROM sentiment_results WHERE news_id = ANY(%s)",
                ([item.id for item in items],),
            )
            await connection.execute(
                "DELETE FROM news_items WHERE id = ANY(%s)", ([item.id for item in items],)
            )


@pytest.mark.asyncio
async def test_news_order_breaks_publication_ties_by_url_then_source() -> None:
    now = datetime(2051, 1, 1, 12, tzinfo=UTC)
    prefix = f"https://example.invalid/news-api/{uuid4()}"
    items = [
        NormalizedNewsItem(
            id=uuid4(),
            source=source,
            url=f"{prefix}/{path}",
            title="Ordering fixture",
            content="",
            published_at=now,
            crawl_time=now,
            related_coins=("BTCUSDT",),
        )
        for path, source in (("b", "A"), ("a", "B"), ("a", "A"))
    ]
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = NewsRepository(connection)
        await repository.save_items(items)
        window, total, unclassified, last_crawl = await repository.read_window(
            coin="BTCUSDT",
            as_of_time=now,
            window_seconds=3600,
            model_version=FINBERT_MODEL_VERSION,
            score_mapping_version=SCORE_MAPPING_VERSION,
            limit=50,
        )
        assert [item.id for item, result in window] == [item.id for item in reversed(items)]
        assert total == unclassified == 3
        assert last_crawl == now
        assert all(result is None for item, result in window)
        await connection.rollback()
