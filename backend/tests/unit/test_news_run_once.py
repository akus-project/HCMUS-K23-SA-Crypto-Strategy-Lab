"""Offline contract tests for the separately invoked news pass."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest

from lab.news import (
    FinBertSentimentAnalyzer,
    FixedSentimentAnalyzer,
    NormalizedNewsItem,
    SecRssNewsProvider,
    SentimentClassification,
    SentimentProbabilities,
    deterministic_news_id,
)
from lab.news.run_once import run_once

NOW = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
FEED = b"""<rss><channel><title>SEC Press Releases</title>
<item><title>Bitcoin custody</title>
<link>https://EXAMPLE.invalid/news/one#first</link>
<description>BTC custody controls</description>
<pubDate>Mon, 14 Dec 2026 09:00:00 GMT</pubDate></item>
<item><title>Duplicate</title>
<link>https://example.invalid/news/one#second</link>
<description>BTC</description>
<pubDate>Mon, 14 Dec 2026 09:05:00 GMT</pubDate></item>
</channel></rss>"""


class MemoryStore:
    def __init__(self) -> None:
        self.items: dict[UUID, NormalizedNewsItem] = {}
        self.classifications: dict[tuple[UUID, str, str], SentimentClassification] = {}

    async def save_items(self, items: Sequence[NormalizedNewsItem]) -> int:
        before = len(self.items)
        for item in items:
            self.items.setdefault(item.id, item)
        return len(self.items) - before

    async def list_unclassified_items(
        self, *, model_version: str, score_mapping_version: str, limit: int = 100
    ) -> Sequence[NormalizedNewsItem]:
        return [
            item
            for item in self.items.values()
            if (item.id, model_version, score_mapping_version) not in self.classifications
        ][:limit]

    async def save_classification(self, result: SentimentClassification) -> bool:
        key = (result.news_id, result.model_version, result.score_mapping_version)
        if key in self.classifications:
            return False
        self.classifications[key] = result
        return True


@pytest.mark.asyncio
async def test_run_once_preserves_first_seen_on_canonical_duplicate_and_retries_failure() -> None:
    store = MemoryStore()
    attempts = 0

    def analyze(text: str) -> SentimentProbabilities:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("private model details must not leak")
        return SentimentProbabilities(positive=0.8, neutral=0.1, negative=0.1)

    analyzer = FixedSentimentAnalyzer(handler=analyze)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=httpx.ByteStream(FEED), request=request)
    )
    async with httpx.AsyncClient(transport=transport) as client:
        provider = SecRssNewsProvider(user_agent="fixture-test/1", client=client)
        first = await run_once(
            providers=[provider],
            news_store=store,
            sentiment_store=store,
            analyzer=analyzer,
            now=NOW,
        )
        second = await run_once(
            providers=[provider],
            news_store=store,
            sentiment_store=store,
            analyzer=analyzer,
            now=NOW + timedelta(minutes=5),
        )
        third = await run_once(
            providers=[provider],
            news_store=store,
            sentiment_store=store,
            analyzer=analyzer,
            now=NOW + timedelta(minutes=10),
        )

    assert first.collection[0].fetched == 2
    assert first.collection[0].stored == 1
    assert (
        first.classification.attempted,
        first.classification.classified,
        first.unclassified,
    ) == (1, 0, 1)
    assert first.status == "partial"
    assert "private model details" not in first.as_dict().__repr__()
    assert second.collection[0].stored == third.collection[0].stored == 0
    assert (second.classification.attempted, second.classification.classified) == (1, 1)
    assert (third.classification.attempted, third.classification.classified) == (0, 0)
    assert len(store.items) == len(store.classifications) == 1
    assert next(iter(store.items.values())).crawl_time == NOW
    assert next(iter(store.classifications.values())).model_version == analyzer.model_version


@pytest.mark.asyncio
async def test_run_once_distinguishes_empty_feed_from_timeout_without_erasing_results() -> None:
    store = MemoryStore()
    analyzer = FixedSentimentAnalyzer()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, stream=httpx.ByteStream(FEED), request=request)
        )
    ) as client:
        populated = await run_once(
            providers=[SecRssNewsProvider(user_agent="fixture-test/1", client=client)],
            news_store=store,
            sentiment_store=store,
            analyzer=analyzer,
            now=NOW,
        )
    assert populated.classification.classified == 1
    original = next(iter(store.classifications.values()))
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                stream=httpx.ByteStream(b"<rss><channel><title>SEC</title></channel></rss>"),
                request=request,
            )
        )
    ) as client:
        empty = await run_once(
            providers=[SecRssNewsProvider(user_agent="fixture-test/1", client=client)],
            news_store=store,
            sentiment_store=store,
            analyzer=analyzer,
            now=NOW,
        )
    assert empty.status == "empty"
    assert empty.collection[0].error is None
    assert empty.collection[0].fetched == 0
    assert empty.collection[0].failure_category is None

    async def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("sensitive URL", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout)) as client:
        failed = await run_once(
            providers=[SecRssNewsProvider(user_agent="fixture-test/1", client=client)],
            news_store=store,
            sentiment_store=store,
            analyzer=analyzer,
            now=NOW + timedelta(minutes=1),
        )
    assert failed.status == "failed"
    assert failed.collection[0].error is not None
    assert failed.collection[0].failure_category == "provider_timeout"
    assert failed.as_dict()["collection"] == [
        {
            "provider": "sec_rss",
            "fetched": 0,
            "stored": 0,
            "status": "error",
            "failure_category": "provider_timeout",
        }
    ]
    assert "sensitive URL" not in repr(failed.as_dict())
    assert empty.classification.attempted == failed.classification.attempted == 0
    assert len(store.items) == len(store.classifications) == 1
    assert next(iter(store.classifications.values())) == original


@pytest.mark.asyncio
async def test_run_once_limits_pending_to_one_hundred_even_when_feed_is_larger() -> None:
    store = MemoryStore()
    for index in range(101):
        url = f"https://example.invalid/news/{index}"
        item = NormalizedNewsItem(
            id=deterministic_news_id("SEC", url),
            source="SEC",
            url=url,
            title=f"Bitcoin story {index}",
            content="BTC",
            published_at=NOW,
            crawl_time=NOW,
            related_coins=("BTCUSDT",),
        )
        store.items[item.id] = item
    analyzer = FixedSentimentAnalyzer()
    result = await run_once(
        providers=[], news_store=store, sentiment_store=store, analyzer=analyzer, now=NOW
    )
    assert result.status == "completed"
    assert (result.classification.attempted, result.classification.classified) == (100, 100)
    assert len(store.classifications) == 100
    assert len(store.items) == 101


@pytest.mark.asyncio
async def test_missing_local_model_assets_cannot_yield_a_prediction() -> None:
    store = MemoryStore()
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=httpx.ByteStream(FEED), request=request)
    )
    analyzer = FinBertSentimentAnalyzer(model_id="invalid/missing", revision="0" * 40)
    async with httpx.AsyncClient(transport=transport) as client:
        blocked = await run_once(
            providers=[SecRssNewsProvider(user_agent="fixture-test/1", client=client)],
            news_store=store,
            sentiment_store=store,
            analyzer=analyzer,
            now=NOW,
        )
    assert blocked.collection[0].stored == 1
    assert (blocked.classification.attempted, blocked.classification.classified) == (1, 0)
    assert blocked.unclassified == 1
    assert blocked.status == "partial"
    assert blocked.classification.failure_categories in {
        ("model_runtime_missing",),
        ("model_assets_unavailable",),
    }
    assert blocked.as_dict()["classification"] == {
        "attempted": 1,
        "classified": 0,
        "unclassified": 1,
        "failed": 1,
        "failure_categories": [blocked.classification.failure_categories[0]],
    }
    assert store.classifications == {}
