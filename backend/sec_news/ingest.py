"""Run one bounded SEC RSS request and store metadata only."""

from __future__ import annotations

import argparse
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urldefrag, urlsplit, urlunsplit

import httpx
import psycopg
from psycopg import Connection

from lab.config import database_url

_FEED_URL = "https://www.sec.gov/news/pressreleases.rss"
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class NewsMetadata:
    source: str
    title: str
    url: str
    published_at: datetime
    first_seen_at: datetime


def parse_rss(data: bytes, first_seen_at: datetime) -> list[NewsMetadata]:
    if first_seen_at.tzinfo is None or first_seen_at.utcoffset() is None:
        raise ValueError("first-seen time must be timezone-aware")
    root = ET.fromstring(data)
    source = (root.findtext("./channel/title") or "").strip()
    if not source:
        raise ValueError("RSS source is required")
    items = []
    for node in root.findall("./channel/item"):
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        date = (node.findtext("pubDate") or "").strip()
        if not title or not link or not date:
            raise ValueError("RSS item lacks required metadata")
        parts = urlsplit(urldefrag(link).url)
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            raise ValueError("RSS item link must be an HTTP URL")
        try:
            published_at = parsedate_to_datetime(date)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("RSS publication time is invalid") from error
        if published_at.tzinfo is None or published_at.utcoffset() is None:
            raise ValueError("RSS publication time must be timezone-aware")
        url = urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))
        items.append(
            NewsMetadata(
                source, title, url, published_at.astimezone(UTC), first_seen_at.astimezone(UTC)
            )
        )
    return items


def ingest_once(client: httpx.Client, connection: Connection) -> int:
    first_seen = datetime.now(UTC)
    data = bytearray()
    with client.stream("GET", _FEED_URL, headers={"Accept-Encoding": "identity"}) as response:
        response.raise_for_status()
        for chunk in response.iter_raw(chunk_size=16 * 1024):
            if len(data) + len(chunk) > _MAX_RESPONSE_BYTES:
                raise ValueError("SEC RSS response exceeds the size limit")
            data.extend(chunk)
    items = parse_rss(bytes(data), first_seen)
    for item in items:
        connection.execute(
            """
            INSERT INTO news_items (source, url, title, published_at, first_seen_at)
            VALUES (%s, %s, %s, %s, %s) ON CONFLICT (source, url) DO NOTHING
            """,
            (item.source, item.url, item.title, item.published_at, item.first_seen_at),
        )
    return len(items)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest SEC RSS metadata once")
    parser.add_argument("--user-agent", required=True)
    args = parser.parse_args(argv)
    user_agent = args.user_agent.strip()
    if not user_agent:
        parser.error("--user-agent must not be empty")
    with httpx.Client(timeout=10, headers={"User-Agent": user_agent}) as client:
        with psycopg.connect(database_url(), connect_timeout=2) as connection:
            count = ingest_once(client, connection)
    print(f"Parsed {count} SEC news metadata item(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
