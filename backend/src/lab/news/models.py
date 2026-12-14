"""Domain models and deterministic normalization helpers for news collection."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urldefrag, urlsplit, urlunsplit
from uuid import NAMESPACE_URL, UUID, uuid5

_BTC_PATTERN = re.compile(r"\b(?:btc|bitcoin|btcusdt)\b", re.IGNORECASE)
_ETH_PATTERN = re.compile(r"\b(?:eth|ethereum|ethusdt)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class NormalizedNewsItem:
    """Normalized news item stored independently of the upstream provider."""

    id: UUID
    source: str
    url: str
    title: str
    content: str
    published_at: datetime
    crawl_time: datetime
    related_coins: tuple[str, ...]


def canonicalize_url(raw_url: str) -> str:
    """Normalize an HTTP/HTTPS URL by stripping fragments and lowercasing scheme/host."""
    parts = urlsplit(urldefrag(raw_url.strip()).url)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError("News item URL must be an HTTP or HTTPS URL")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))


def extract_related_coins(title: str, content: str) -> tuple[str, ...]:
    """Deterministically tag supported market symbols mentioned in title or content."""
    text = f"{title}\n{content}"
    coins: list[str] = []
    if _BTC_PATTERN.search(text):
        coins.append("BTCUSDT")
    if _ETH_PATTERN.search(text):
        coins.append("ETHUSDT")
    return tuple(coins)


def deterministic_news_id(source: str, canonical_url: str) -> UUID:
    """Derive a stable UUIDv5 from the normalized (source, canonical_url) identity."""
    return uuid5(NAMESPACE_URL, f"{source}\n{canonical_url}")


def require_utc(value: datetime, *, field_name: str) -> datetime:
    """Validate that a datetime is timezone-aware and convert it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return value.astimezone(UTC)
