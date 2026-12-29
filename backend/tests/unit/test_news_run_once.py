"""Unit tests for the one-pass operator entrypoint over the approved news feeds."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest

from lab.news import (
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    FinBertSentimentAnalyzer,
    FixedSentimentAnalyzer,
    NormalizedNewsItem,
    SecRssNewsProvider,
    SentimentClassification,
    SentimentProbabilities,
    SentimentSnapshot,
    deterministic_news_id,
)
from lab.news.run_once import (
    MAX_PENDING_BATCH,
    create_operator_analyzer,
    run_pass,
)

RUNTIME_RSS = b"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
  <channel>
    <title>Runtime Pass Feed</title>
    <item>
      <title>SEC Approves Bitcoin Custody Guidance</title>
      <link>https://EXAMPLE.invalid/runtime/one#section-a</link>
      <description>Guidance covers BTC custody controls.</description>
      <pubDate>Mon, 14 Dec 2026 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Duplicate Canonical Story</title>
      <link>https://example.invalid/runtime/one#section-b</link>
      <description>Should collapse by canonical URL.</description>
      <pubDate>Mon, 14 Dec 2026 09:05:00 GMT</pubDate>
    </item>
    <item>
      <title>SEC Reviews Ethereum Disclosures</title>
      <link>https://example.invalid/runtime/two</link>
      <description>ETH disclosure review.</description>
      <pubDate>Mon, 14 Dec 2026 09:10:00 GMT</pubDate>
    </item>
  </channel>
</rss>"""


class InMemoryNewsStore:
    """First-seen retention and canonical deduplication matching the repository."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], NormalizedNewsItem] = {}

    async def save_items(self, items: Sequence[NormalizedNewsItem]) -> int:
        inserted = 0
        for item in items:
            key = (item.source, item.url)
            if key not in self.items:
                self.items[key] = item
                inserted += 1
        return inserted


class InMemorySentimentStore:
    """Pending selection and idempotent classification storage for one model/mapping."""

    def __init__(self, news_store: InMemoryNewsStore) -> None:
        self._news_store = news_store
        self.classifications: dict[tuple[UUID, str, str], SentimentClassification] = {}
        self.snapshots: list[SentimentSnapshot] = []

    async def list_unclassified_items(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        limit: int = 100,
    ) -> list[NormalizedNewsItem]:
        pending = [
            item
            for item in self._news_store.items.values()
            if (item.id, model_version, score_mapping_version) not in self.classifications
        ]
        pending.sort(key=lambda item: (item.published_at, item.url))
        return pending[:limit]

    async def save_classification(self, classification: SentimentClassification) -> bool:
        key = (
            classification.news_id,
            classification.model_version,
            classification.score_mapping_version,
        )
        if key in self.classifications:
            return False
        self.classifications[key] = classification
        return True

    async def list_eligible_classifications(
        self,
        *,
        coin: str,
        as_of_time: datetime,
        window_seconds: int,
        model_version: str,
        score_mapping_version: str,
    ) -> Sequence[SentimentClassification]:
        window_start = as_of_time - timedelta(seconds=window_seconds)
        return [
            self.classifications[(item.id, model_version, score_mapping_version)]
            for item in sorted(
                self._news_store.items.values(), key=lambda it: (it.published_at, it.url)
            )
            if coin in item.related_coins
            and window_start < item.published_at <= as_of_time
            and item.crawl_time <= as_of_time
            and (item.id, model_version, score_mapping_version) in self.classifications
        ]

    async def save_snapshot(self, snapshot: SentimentSnapshot) -> bool:
        self.snapshots.append(snapshot)
        return True


class CountingProvider:
    """NewsProvider test double counting fetches and optionally failing."""

    def __init__(
        self,
        name: str = "approved_feed",
        *,
        items: Sequence[NormalizedNewsItem] = (),
        error: Exception | None = None,
    ) -> None:
        self._name = name
        self._items = list(items)
        self._error = error
        self.fetch_calls = 0

    @property
    def provider_name(self) -> str:
        return self._name

    async def fetch(self, *, crawl_time: datetime | None = None) -> Sequence[NormalizedNewsItem]:
        self.fetch_calls += 1
        if self._error is not None:
            raise self._error
        return list(self._items)


def _make_item(
    suffix: str,
    *,
    published_at: datetime | None = None,
    crawl_time: datetime | None = None,
) -> NormalizedNewsItem:
    published = published_at or datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
    url = f"https://example.invalid/run-once/{suffix}"
    return NormalizedNewsItem(
        id=deterministic_news_id("Runtime Pass Feed", url),
        source="Runtime Pass Feed",
        url=url,
        title=f"Bitcoin item {suffix}",
        content=f"Body {suffix}",
        published_at=published,
        crawl_time=crawl_time or datetime(2026, 12, 14, 10, 0, tzinfo=UTC),
        related_coins=("BTCUSDT",),
    )


def test_operator_analyzer_is_the_pinned_local_model() -> None:
    analyzer = create_operator_analyzer()

    assert isinstance(analyzer, FinBertSentimentAnalyzer)
    assert analyzer.model_version == FINBERT_MODEL_VERSION
    assert analyzer.score_mapping_version == SCORE_MAPPING_VERSION


@pytest.mark.asyncio
async def test_missing_model_assets_cannot_yield_a_prediction() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    item = _make_item("missing-assets", crawl_time=crawl_time)
    news_store = InMemoryNewsStore()
    sentiment_store = InMemorySentimentStore(news_store)
    analyzer = FinBertSentimentAnalyzer(model_id="invalid/missing", revision="0" * 40)

    result = await run_pass(
        providers=[CountingProvider(items=[item])],
        news_store=news_store,
        analyzer=analyzer,
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert result.stored == 1
    assert result.classified == 0
    assert result.unclassified == 1
    assert result.succeeded is False
    assert len(result.sentiment.failure_categories) == 1
    assert result.sentiment.failure_categories[0] in {
        "model_runtime_missing",
        "model_assets_unavailable",
    }
    assert sentiment_store.classifications == {}
    with pytest.raises((ModuleNotFoundError, OSError)):
        analyzer.analyze("Bitcoin custody guidance")


@pytest.mark.asyncio
async def test_pass_fetches_once_and_bounds_a_single_pending_batch() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    items = [
        _make_item(
            f"pending-{index}",
            published_at=datetime(2026, 12, 14, 9, 0, tzinfo=UTC),
            crawl_time=crawl_time,
        )
        for index in range(150)
    ]
    provider = CountingProvider(items=items)
    news_store = InMemoryNewsStore()
    sentiment_store = InMemorySentimentStore(news_store)
    analyzer = FixedSentimentAnalyzer()

    first = await run_pass(
        providers=[provider],
        news_store=news_store,
        analyzer=analyzer,
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert provider.fetch_calls == 1
    assert first.fetched == 150
    assert first.stored == 150
    assert first.status == "collected"
    assert first.succeeded is True
    assert first.sentiment.attempted == MAX_PENDING_BATCH
    assert first.classified == MAX_PENDING_BATCH
    assert first.unclassified == 0
    assert len(sentiment_store.classifications) == MAX_PENDING_BATCH

    second = await run_pass(
        providers=[provider],
        news_store=news_store,
        analyzer=analyzer,
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert provider.fetch_calls == 2
    assert second.stored == 0
    assert second.sentiment.attempted == 150 - MAX_PENDING_BATCH
    assert second.classified == 150 - MAX_PENDING_BATCH
    assert len(sentiment_store.classifications) == 150


@pytest.mark.asyncio
async def test_repeated_pass_deduplicates_canonical_urls_and_keeps_first_seen() -> None:
    crawl_one = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    crawl_two = datetime(2026, 12, 14, 10, 5, tzinfo=UTC)
    requests = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(200, stream=httpx.ByteStream(RUNTIME_RSS), request=request)

    news_store = InMemoryNewsStore()
    sentiment_store = InMemorySentimentStore(news_store)
    analyzer = FixedSentimentAnalyzer()

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        provider = SecRssNewsProvider(user_agent="csl-test/1.0", client=client)
        first = await run_pass(
            providers=[provider],
            news_store=news_store,
            analyzer=analyzer,
            sentiment_store=sentiment_store,
            crawl_time=crawl_one,
        )
        second = await run_pass(
            providers=[provider],
            news_store=news_store,
            analyzer=analyzer,
            sentiment_store=sentiment_store,
            crawl_time=crawl_two,
        )

    assert requests == 2
    assert first.fetched == 3
    assert first.stored == 2
    assert second.fetched == 3
    assert second.stored == 0
    assert second.classified == 0
    assert second.status == "collected"
    assert len(news_store.items) == 2
    assert {item.crawl_time for item in news_store.items.values()} == {crawl_one}
    assert len(sentiment_store.classifications) == 2


@pytest.mark.asyncio
async def test_empty_feed_is_distinct_from_provider_failure() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    news_store = InMemoryNewsStore()
    sentiment_store = InMemorySentimentStore(news_store)
    analyzer = FixedSentimentAnalyzer()

    empty = await run_pass(
        providers=[CountingProvider()],
        news_store=news_store,
        analyzer=analyzer,
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert empty.status == "empty"
    assert empty.fetched == 0
    assert empty.stored == 0
    assert empty.succeeded is True
    assert empty.to_report()["providers"] == [
        {"provider": "approved_feed", "fetched": 0, "stored": 0, "failure_category": None}
    ]

    timeout_error = httpx.ReadTimeout("feed deadline exceeded")
    failed = await run_pass(
        providers=[CountingProvider(error=timeout_error)],
        news_store=news_store,
        analyzer=analyzer,
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert failed.status == "failed"
    assert failed.fetched == 0
    assert failed.succeeded is False
    report = failed.to_report()
    assert report["providers"] == [
        {
            "provider": "approved_feed",
            "fetched": 0,
            "stored": 0,
            "failure_category": "provider_timeout",
        }
    ]
    assert "feed deadline exceeded" not in json.dumps(report)

    partial = await run_pass(
        providers=[
            CountingProvider("failing_feed", error=timeout_error),
            CountingProvider("second_feed", items=[_make_item("partial")]),
        ],
        news_store=news_store,
        analyzer=analyzer,
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert partial.status == "partial"
    assert partial.fetched == 1
    assert partial.stored == 1
    assert partial.succeeded is False
    assert partial.to_report()["providers"] == [
        {
            "provider": "failing_feed",
            "fetched": 0,
            "stored": 0,
            "failure_category": "provider_timeout",
        },
        {"provider": "second_feed", "fetched": 1, "stored": 1, "failure_category": None},
    ]


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (httpx.ReadTimeout("timed out"), "provider_timeout"),
        (httpx.ConnectError("unreachable"), "provider_unreachable"),
        (
            httpx.HTTPStatusError(
                "server error",
                request=httpx.Request("GET", "https://example.invalid/feed"),
                response=httpx.Response(503),
            ),
            "provider_http_status",
        ),
        (ValueError("RSS item lacks required metadata"), "invalid_feed"),
        (RuntimeError("boom"), "unexpected_error"),
    ],
)
@pytest.mark.asyncio
async def test_provider_failures_publish_only_a_safe_category(
    error: Exception, category: str
) -> None:
    news_store = InMemoryNewsStore()
    result = await run_pass(
        providers=[CountingProvider(error=error)],
        news_store=news_store,
        analyzer=FixedSentimentAnalyzer(),
        sentiment_store=InMemorySentimentStore(news_store),
        crawl_time=datetime(2026, 12, 14, 10, 0, tzinfo=UTC),
    )

    assert result.to_report()["providers"] == [
        {
            "provider": "approved_feed",
            "fetched": 0,
            "stored": 0,
            "failure_category": category,
        }
    ]


@pytest.mark.asyncio
async def test_missing_model_keeps_articles_unclassified_and_retry_classifies_once() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    item = _make_item("recovery", crawl_time=crawl_time)
    provider = CountingProvider(items=[item])
    news_store = InMemoryNewsStore()
    sentiment_store = InMemorySentimentStore(news_store)

    def missing_assets(text: str) -> SentimentProbabilities:
        raise OSError("model assets are unavailable")

    failed = await run_pass(
        providers=[provider],
        news_store=news_store,
        analyzer=FixedSentimentAnalyzer(handler=missing_assets),
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert failed.status == "collected"
    assert failed.stored == 1
    assert failed.classified == 0
    assert failed.unclassified == 1
    assert failed.sentiment.failure_categories == ("model_assets_unavailable",)
    assert failed.succeeded is False
    assert len(news_store.items) == 1
    assert sentiment_store.classifications == {}

    recovered = await run_pass(
        providers=[provider],
        news_store=news_store,
        analyzer=FixedSentimentAnalyzer(
            default=SentimentProbabilities(positive=0.9, neutral=0.05, negative=0.05)
        ),
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert recovered.status == "collected"
    assert recovered.stored == 0
    assert recovered.sentiment.attempted == 1
    assert recovered.classified == 1
    assert recovered.unclassified == 0
    assert recovered.succeeded is True

    repeat = await run_pass(
        providers=[provider],
        news_store=news_store,
        analyzer=FixedSentimentAnalyzer(),
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    assert repeat.sentiment.attempted == 0
    assert repeat.classified == 0
    assert len(sentiment_store.classifications) == 1


class RejectingSentimentStore(InMemorySentimentStore):
    """Test double for a concurrent pass that already stored the classification."""

    async def save_classification(self, classification: SentimentClassification) -> bool:
        return False


@pytest.mark.asyncio
async def test_counts_do_not_overstate_a_rejected_duplicate_save() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    news_store = InMemoryNewsStore()
    sentiment_store = RejectingSentimentStore(news_store)

    result = await run_pass(
        providers=[CountingProvider(items=[_make_item("raced", crawl_time=crawl_time)])],
        news_store=news_store,
        analyzer=FixedSentimentAnalyzer(),
        sentiment_store=sentiment_store,
        crawl_time=crawl_time,
    )

    report = result.to_report()
    assert report["attempted"] == 1
    assert report["classified"] == 0
    assert report["unclassified"] == 0
    assert result.sentiment.failed == 0
    assert sentiment_store.classifications == {}


@pytest.mark.parametrize("limit", [0, MAX_PENDING_BATCH + 1])
@pytest.mark.asyncio
async def test_pending_batch_limit_is_bounded(limit: int) -> None:
    news_store = InMemoryNewsStore()

    with pytest.raises(ValueError, match="limit"):
        await run_pass(
            providers=[CountingProvider()],
            news_store=news_store,
            analyzer=FixedSentimentAnalyzer(),
            sentiment_store=InMemorySentimentStore(news_store),
            limit=limit,
        )
