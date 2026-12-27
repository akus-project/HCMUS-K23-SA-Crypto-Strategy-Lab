"""SEC Press Releases RSS adapter implementing the NewsProvider port."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from lab.news.models import (
    NormalizedNewsItem,
    canonicalize_url,
    deterministic_news_id,
    extract_related_coins,
    require_utc,
)

SEC_PRESS_RELEASES_URL = "https://www.sec.gov/news/pressreleases.rss"
COINDESK_RSS_URL = "https://www.coindesk.com/arc/outboundfeeds/rss/"
COINTELEGRAPH_RSS_URL = "https://cointelegraph.com/rss"
DEFAULT_RSS_USER_AGENT = "CryptoStrategyLab/0.1 (news-collector)"
MAX_RSS_RESPONSE_BYTES = 2 * 1024 * 1024


def parse_rss_feed(
    data: bytes,
    *,
    crawl_time: datetime,
    source_override: str | None = None,
) -> list[NormalizedNewsItem]:
    """Parse an RSS 2.0 payload into normalized news items."""
    crawl_utc = require_utc(crawl_time, field_name="crawl_time")
    root = ET.fromstring(data)
    source = (source_override or root.findtext("./channel/title") or "").strip()
    if not source:
        raise ValueError("RSS source is required")

    items: list[NormalizedNewsItem] = []
    for node in root.findall("./channel/item"):
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        pub_date = (node.findtext("pubDate") or "").strip()
        content = (node.findtext("description") or "").strip()
        if not title or not link or not pub_date:
            raise ValueError("RSS item lacks required metadata")

        url = canonicalize_url(link)
        try:
            published_raw = parsedate_to_datetime(pub_date)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("RSS publication time is invalid") from error
        published_at = require_utc(published_raw, field_name="published_at")

        items.append(
            NormalizedNewsItem(
                id=deterministic_news_id(source, url),
                source=source,
                url=url,
                title=title,
                content=content,
                published_at=published_at,
                crawl_time=crawl_utc,
                related_coins=extract_related_coins(title, content),
            )
        )
    return items


class RssNewsProvider:
    """Bounded HTTPX RSS 2.0 provider implementing the NewsProvider port."""

    def __init__(
        self,
        *,
        provider_name: str,
        feed_url: str,
        user_agent: str,
        source_override: str | None = None,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        cleaned_name = provider_name.strip()
        cleaned_url = feed_url.strip()
        cleaned_agent = user_agent.strip()
        if not cleaned_name:
            raise ValueError("provider_name must not be empty")
        if not cleaned_url:
            raise ValueError("feed_url must not be empty")
        if not cleaned_agent:
            raise ValueError("user_agent must not be empty")
        self._provider_name = cleaned_name
        self._feed_url = cleaned_url
        self._user_agent = cleaned_agent
        self._source_override = source_override
        self._client = client
        self._timeout_seconds = timeout_seconds

    @property
    def provider_name(self) -> str:
        return self._provider_name

    async def fetch(self, *, crawl_time: datetime | None = None) -> list[NormalizedNewsItem]:
        crawl_utc = require_utc(crawl_time or datetime.now(UTC), field_name="crawl_time")
        if self._client is not None:
            payload = await self._download(self._client)
        else:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                follow_redirects=True,
                headers={"User-Agent": self._user_agent},
            ) as owned_client:
                payload = await self._download(owned_client)
        return parse_rss_feed(
            payload,
            crawl_time=crawl_utc,
            source_override=self._source_override,
        )

    async def _download(self, client: httpx.AsyncClient) -> bytes:
        data = bytearray()
        headers = {
            "Accept-Encoding": "identity",
            "User-Agent": self._user_agent,
        }
        async with client.stream("GET", self._feed_url, headers=headers) as response:
            response.raise_for_status()
            async for chunk in response.aiter_raw(chunk_size=16 * 1024):
                if len(data) + len(chunk) > MAX_RSS_RESPONSE_BYTES:
                    raise ValueError("RSS response exceeds the size limit")
                data.extend(chunk)
        return bytes(data)


class SecRssNewsProvider(RssNewsProvider):
    """Bounded HTTPX RSS provider for SEC press releases."""

    def __init__(
        self,
        *,
        user_agent: str,
        feed_url: str = SEC_PRESS_RELEASES_URL,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        super().__init__(
            provider_name="sec_rss",
            feed_url=feed_url,
            user_agent=user_agent,
            client=client,
            timeout_seconds=timeout_seconds,
        )


def create_default_news_providers(
    user_agent: str = DEFAULT_RSS_USER_AGENT,
) -> tuple[RssNewsProvider, ...]:
    """Return the default isolated RSS providers for live news collection."""
    return (
        RssNewsProvider(
            provider_name="coindesk_rss",
            feed_url=COINDESK_RSS_URL,
            source_override="CoinDesk",
            user_agent=user_agent,
        ),
        RssNewsProvider(
            provider_name="cointelegraph_rss",
            feed_url=COINTELEGRAPH_RSS_URL,
            source_override="Cointelegraph",
            user_agent=user_agent,
        ),
        SecRssNewsProvider(user_agent=user_agent),
    )
