"""PostgreSQL storage and deduplication for normalized news items."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from psycopg import AsyncConnection

from lab.news.models import NormalizedNewsItem, require_utc


class NewsRepository:
    """Append-only PostgreSQL repository for normalized news items."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def save_items(self, items: Sequence[NormalizedNewsItem]) -> int:
        inserted = 0
        for item in items:
            cursor = await self._connection.execute(
                """
                INSERT INTO news_items (
                    id, source, url, title, content, published_at, first_seen_at, related_coins
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (source, url) DO NOTHING
                RETURNING id
                """,
                (
                    item.id,
                    item.source,
                    item.url,
                    item.title,
                    item.content,
                    item.published_at,
                    item.crawl_time,
                    list(item.related_coins),
                ),
            )
            if await cursor.fetchone() is not None:
                inserted += 1
        return inserted

    async def list_items(
        self, *, coin: str | None = None, limit: int = 50
    ) -> list[NormalizedNewsItem]:
        if limit <= 0:
            raise ValueError("limit must be positive")
        if coin is not None:
            cursor = await self._connection.execute(
                """
                SELECT id, source, url, title, content, published_at, first_seen_at, related_coins
                FROM news_items
                WHERE %s = ANY(related_coins)
                ORDER BY published_at DESC, url ASC
                LIMIT %s
                """,
                (coin, limit),
            )
        else:
            cursor = await self._connection.execute(
                """
                SELECT id, source, url, title, content, published_at, first_seen_at, related_coins
                FROM news_items
                ORDER BY published_at DESC, url ASC
                LIMIT %s
                """,
                (limit,),
            )
        rows = await cursor.fetchall()
        return [_row_to_item(row) for row in rows]


def _row_to_item(row: tuple[object, ...]) -> NormalizedNewsItem:
    item_id, source, url, title, content, published_at, first_seen_at, related_coins = row
    assert isinstance(item_id, UUID)
    assert isinstance(source, str)
    assert isinstance(url, str)
    assert isinstance(title, str)
    assert isinstance(content, str)
    assert isinstance(published_at, datetime)
    assert isinstance(first_seen_at, datetime)
    assert isinstance(related_coins, list)
    return NormalizedNewsItem(
        id=item_id,
        source=source,
        url=url,
        title=title,
        content=content,
        published_at=require_utc(published_at, field_name="published_at"),
        crawl_time=require_utc(first_seen_at, field_name="first_seen_at"),
        related_coins=tuple(str(coin) for coin in related_coins),
    )
