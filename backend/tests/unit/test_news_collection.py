"""Unit and contract tests for news collection, normalization, and isolation."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

import httpx
import pytest

from lab.news import (
    COINDESK_RSS_URL,
    COINTELEGRAPH_RSS_URL,
    MAX_RSS_RESPONSE_BYTES,
    SEC_PRESS_RELEASES_URL,
    NewsCollectionService,
    NormalizedNewsItem,
    RssNewsProvider,
    SecRssNewsProvider,
    canonicalize_url,
    create_default_news_providers,
    deterministic_news_id,
    extract_related_coins,
    parse_rss_feed,
)

SAMPLE_SEC_FEED = b"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
  <channel>
    <title>SEC Press Releases</title>
    <item>
      <title>SEC Charges Operator Over Bitcoin ETF Claims</title>
      <link>https://WWW.SEC.GOV/newsroom/press-releases/2026-10#top</link>
      <description>Enforcement action involving BTC and Ethereum disclosures.</description>
      <pubDate>Mon, 14 Dec 2026 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>SEC Announces Routine Market Structure Roundtable</title>
      <link>https://www.sec.gov/newsroom/press-releases/2026-11</link>
      <pubDate>Mon, 14 Dec 2026 08:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>"""


class InMemoryNewsStore:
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


class StaticSecondProvider:
    def __init__(self, items: Sequence[NormalizedNewsItem]) -> None:
        self._items = list(items)

    @property
    def provider_name(self) -> str:
        return "second_provider"

    async def fetch(self, *, crawl_time: datetime | None = None) -> Sequence[NormalizedNewsItem]:
        return list(self._items)


class FailingProvider:
    @property
    def provider_name(self) -> str:
        return "failing_provider"

    async def fetch(self, *, crawl_time: datetime | None = None) -> Sequence[NormalizedNewsItem]:
        raise RuntimeError("upstream feed timed out")


def test_parse_rss_feed_normalizes_all_required_fields() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    items = parse_rss_feed(SAMPLE_SEC_FEED, crawl_time=crawl_time)

    assert len(items) == 2
    first = items[0]
    assert isinstance(first.id, UUID)
    assert first.source == "SEC Press Releases"
    assert first.url == "https://www.sec.gov/newsroom/press-releases/2026-10"
    assert first.title == "SEC Charges Operator Over Bitcoin ETF Claims"
    assert first.content == "Enforcement action involving BTC and Ethereum disclosures."
    assert first.published_at == datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
    assert first.crawl_time == crawl_time
    assert first.related_coins == ("BTCUSDT", "ETHUSDT")

    second = items[1]
    assert second.content == ""
    assert second.related_coins == ()


@pytest.mark.parametrize(
    ("title", "content", "expected"),
    [
        ("Bitcoin rallies", "Analysts track BTCUSDT", ("BTCUSDT",)),
        ("Ethereum upgrade", "ETH staking flows", ("ETHUSDT",)),
        ("BTC and ETH diverge", "", ("BTCUSDT", "ETHUSDT")),
        ("Quarterly filing review", "Corporate governance", ()),
    ],
)
def test_extract_related_coins(title: str, content: str, expected: tuple[str, ...]) -> None:
    assert extract_related_coins(title, content) == expected


@pytest.mark.parametrize(
    "raw_url",
    [
        "javascript:alert(1)",
        "ftp://example.com/feed.xml",
        "/relative/path",
        "",
    ],
)
def test_canonicalize_url_rejects_non_http_urls(raw_url: str) -> None:
    with pytest.raises(ValueError):
        canonicalize_url(raw_url)


@pytest.mark.parametrize(
    "payload",
    [
        b"<rss><channel><item /></channel></rss>",
        b"<rss><channel><title>SEC</title><item><title>No link</title></item></channel></rss>",
        SAMPLE_SEC_FEED.replace(b"Mon, 14 Dec 2026 09:00:00 GMT", b"not-a-date"),
        SAMPLE_SEC_FEED.replace(b"Mon, 14 Dec 2026 09:00:00 GMT", b"14 Dec 2026 09:00:00"),
    ],
)
def test_parse_rss_feed_rejects_invalid_items(payload: bytes) -> None:
    with pytest.raises(ValueError):
        parse_rss_feed(payload, crawl_time=datetime(2026, 12, 14, 10, 0, tzinfo=UTC))


def test_parse_rss_feed_requires_timezone_aware_crawl_time() -> None:
    with pytest.raises(ValueError):
        parse_rss_feed(SAMPLE_SEC_FEED, crawl_time=datetime(2026, 12, 14, 10, 0))


def test_sec_provider_requires_nonempty_user_agent() -> None:
    with pytest.raises(ValueError):
        SecRssNewsProvider(user_agent="   ")


@pytest.mark.asyncio
async def test_sec_provider_enforces_response_size_limit() -> None:
    oversized = b"x" * (MAX_RSS_RESPONSE_BYTES + 1)
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, stream=httpx.ByteStream(oversized), request=req)
    )
    async with httpx.AsyncClient(transport=transport) as client:
        provider = SecRssNewsProvider(user_agent="csl-test/1.0", client=client)
        with pytest.raises(ValueError, match="size limit"):
            await provider.fetch(crawl_time=datetime(2026, 12, 14, 10, 0, tzinfo=UTC))


@pytest.mark.asyncio
async def test_second_provider_and_failure_isolation_via_port() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, stream=httpx.ByteStream(SAMPLE_SEC_FEED), request=req)
    )
    second_url = "https://partner.example/news/eth-update"
    second_item = NormalizedNewsItem(
        id=deterministic_news_id("Partner Feed", second_url),
        source="Partner Feed",
        url=second_url,
        title="Ethereum client release",
        content="ETH network update",
        published_at=datetime(2026, 12, 14, 9, 30, tzinfo=UTC),
        crawl_time=crawl_time,
        related_coins=("ETHUSDT",),
    )
    store = InMemoryNewsStore()

    async with httpx.AsyncClient(transport=transport) as client:
        sec_provider = SecRssNewsProvider(user_agent="csl-test/1.0", client=client)
        service = NewsCollectionService(
            providers=[FailingProvider(), sec_provider, StaticSecondProvider([second_item])],
            store=store,
        )
        results = await service.collect_once(crawl_time=crawl_time)

    assert len(results) == 3
    assert results[0].provider == "failing_provider"
    assert results[0].error == "upstream feed timed out"
    assert results[0].stored == 0

    assert results[1].provider == "sec_rss"
    assert results[1].fetched == 2
    assert results[1].stored == 2
    assert results[1].error is None

    assert results[2].provider == "second_provider"
    assert results[2].fetched == 1
    assert results[2].stored == 1
    assert len(store.items) == 3


@pytest.mark.asyncio
async def test_rss_provider_supports_custom_feed_and_source_override() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, stream=httpx.ByteStream(SAMPLE_SEC_FEED), request=req)
    )
    async with httpx.AsyncClient(transport=transport) as client:
        provider = RssNewsProvider(
            provider_name="coindesk_rss",
            feed_url=COINDESK_RSS_URL,
            source_override="CoinDesk",
            user_agent="csl-test/1.0",
            client=client,
        )
        items = await provider.fetch(crawl_time=crawl_time)

    assert provider.provider_name == "coindesk_rss"
    assert len(items) == 2
    assert items[0].source == "CoinDesk"


def test_create_default_news_providers_includes_crypto_and_sec_feeds() -> None:
    providers = create_default_news_providers()
    assert [provider.provider_name for provider in providers] == [
        "coindesk_rss",
        "cointelegraph_rss",
        "sec_rss",
    ]
    assert providers[0]._feed_url == COINDESK_RSS_URL
    assert providers[1]._feed_url == COINTELEGRAPH_RSS_URL
    assert providers[2]._feed_url == SEC_PRESS_RELEASES_URL
