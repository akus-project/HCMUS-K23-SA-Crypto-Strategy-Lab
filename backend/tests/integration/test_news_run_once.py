"""Fixture-only PostgreSQL acceptance for one-pass collection and replay."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from psycopg import AsyncConnection

from lab.news import (
    FixedSentimentAnalyzer,
    NewsRepository,
    SecRssNewsProvider,
    SentimentProbabilities,
    SentimentRepository,
)
from lab.news.run_once import run_once

T = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
FEED = b"""<rss><channel><title>SEC Press Releases</title>
<item><title>Bitcoin guidance</title><link>https://EXAMPLE.invalid/issue63/one#first</link>
<description>BTC custody</description><pubDate>Mon, 14 Dec 2026 09:30:00 GMT</pubDate></item>
<item><title>Duplicate</title><link>https://example.invalid/issue63/one#second</link>
<description>BTC duplicate</description><pubDate>Mon, 14 Dec 2026 09:40:00 GMT</pubDate></item>
</channel></rss>"""


@pytest.mark.asyncio
async def test_one_pass_stores_canonical_item_and_recovers_without_duplicate_prediction() -> None:
    calls = 0

    def analyze(text: str) -> SentimentProbabilities:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("missing fixture model")
        return SentimentProbabilities(positive=0.9, neutral=0.05, negative=0.05)

    analyzer = FixedSentimentAnalyzer(handler=analyze)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=httpx.ByteStream(FEED), request=request)
    )
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        news = NewsRepository(connection)
        sentiment = SentimentRepository(connection)
        async with httpx.AsyncClient(transport=transport) as client:
            provider = SecRssNewsProvider(user_agent="fixture-test/1", client=client)
            first = await run_once(
                providers=[provider],
                news_store=news,
                sentiment_store=sentiment,
                analyzer=analyzer,
                now=T,
            )
            second = await run_once(
                providers=[provider],
                news_store=news,
                sentiment_store=sentiment,
                analyzer=analyzer,
                now=T + timedelta(minutes=5),
            )
            third = await run_once(
                providers=[provider],
                news_store=news,
                sentiment_store=sentiment,
                analyzer=analyzer,
                now=T + timedelta(minutes=10),
            )
        assert (first.collection[0].fetched, first.collection[0].stored) == (2, 1)
        assert (first.classification.attempted, first.classification.failed) == (1, 1)
        assert (second.collection[0].stored, second.classification.classified) == (0, 1)
        assert (third.collection[0].stored, third.classification.attempted) == (0, 0)
        assert calls == 2
        items = await news.list_items(coin="BTCUSDT")
        assert len(items) == 1
        assert items[0].crawl_time == T
        assert items[0].title == "Bitcoin guidance"
        rows = await connection.execute(
            "SELECT label, confidence, score, model_version, score_mapping_version "
            "FROM sentiment_results WHERE news_id = %s",
            (items[0].id,),
        )
        assert await rows.fetchall() == [
            ("POSITIVE", 0.9, pytest.approx(0.85), analyzer.model_version, "v1")
        ]
        await connection.rollback()
