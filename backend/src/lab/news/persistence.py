"""PostgreSQL storage and deduplication for normalized news items."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID

from psycopg import AsyncConnection

from lab.news.models import NormalizedNewsItem, require_utc
from lab.news.sentiment import (
    SentimentClassification,
    SentimentLabel,
    SentimentRecord,
    SentimentSnapshot,
)


class NewsRepository:
    """Append-only PostgreSQL repository for normalized news items."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def read_window(
        self,
        *,
        coin: str,
        as_of_time: datetime,
        window_seconds: int,
        model_version: str,
        score_mapping_version: str,
        limit: int,
    ) -> tuple[
        list[tuple[NormalizedNewsItem, SentimentClassification | None]], int, int, datetime | None
    ]:
        as_of_utc = require_utc(as_of_time, field_name="as_of_time")
        cursor = await self._connection.execute(
            """
            SELECT ni.id, ni.source, ni.url, ni.title, ni.content, ni.published_at,
                   ni.first_seen_at, ni.related_coins,
                   sr.news_id, sr.label, sr.confidence, sr.score,
                   sr.model_version, sr.score_mapping_version, sr.created_at,
                   count(*) OVER (),
                   count(*) FILTER (WHERE sr.news_id IS NULL) OVER (),
                   max(ni.first_seen_at) OVER ()
            FROM news_items ni
            LEFT JOIN sentiment_results sr
              ON sr.news_id = ni.id AND sr.model_version = %s AND sr.score_mapping_version = %s
            WHERE %s = ANY(ni.related_coins)
              AND ni.published_at > %s AND ni.published_at <= %s AND ni.first_seen_at <= %s
            ORDER BY ni.published_at DESC, ni.url ASC, ni.source ASC
            LIMIT %s
            """,
            (
                model_version,
                score_mapping_version,
                coin,
                as_of_utc - timedelta(seconds=window_seconds),
                as_of_utc,
                as_of_utc,
                limit,
            ),
        )
        rows = await cursor.fetchall()
        items = [
            (_row_to_item(row[:8]), None if row[8] is None else _row_to_classification(row[8:15]))
            for row in rows
        ]
        return (
            (items, int(rows[0][15]), int(rows[0][16]), rows[0][17]) if rows else ([], 0, 0, None)
        )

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


class SentimentRepository:
    """Append-only PostgreSQL repository for sentiment results and snapshots."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def list_unclassified_items(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        limit: int = 100,
    ) -> list[NormalizedNewsItem]:
        if limit <= 0:
            raise ValueError("limit must be positive")
        cursor = await self._connection.execute(
            """
            SELECT ni.id, ni.source, ni.url, ni.title, ni.content,
                   ni.published_at, ni.first_seen_at, ni.related_coins
            FROM news_items ni
            LEFT JOIN sentiment_results sr
              ON sr.news_id = ni.id
             AND sr.model_version = %s
             AND sr.score_mapping_version = %s
            WHERE sr.news_id IS NULL
            ORDER BY ni.published_at ASC, ni.url ASC
            LIMIT %s
            """,
            (model_version, score_mapping_version, limit),
        )
        rows = await cursor.fetchall()
        return [_row_to_item(row) for row in rows]

    async def save_classification(self, classification: SentimentClassification) -> bool:
        cursor = await self._connection.execute(
            """
            INSERT INTO sentiment_results (
                news_id, label, score, confidence,
                model_version, score_mapping_version, created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (news_id, model_version, score_mapping_version) DO NOTHING
            RETURNING news_id
            """,
            (
                classification.news_id,
                classification.label,
                classification.score,
                classification.confidence,
                classification.model_version,
                classification.score_mapping_version,
                classification.created_at,
            ),
        )
        return await cursor.fetchone() is not None

    async def list_eligible_classifications(
        self,
        *,
        coin: str,
        as_of_time: datetime,
        window_seconds: int,
        model_version: str,
        score_mapping_version: str,
    ) -> list[SentimentClassification]:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        as_of_utc = require_utc(as_of_time, field_name="as_of_time")
        window_start = as_of_utc - timedelta(seconds=window_seconds)
        cursor = await self._connection.execute(
            """
            SELECT sr.news_id, sr.label, sr.confidence, sr.score,
                   sr.model_version, sr.score_mapping_version, sr.created_at
            FROM sentiment_results sr
            JOIN news_items ni ON ni.id = sr.news_id
            WHERE %s = ANY(ni.related_coins)
              AND sr.model_version = %s
              AND sr.score_mapping_version = %s
              AND ni.published_at > %s
              AND ni.published_at <= %s
              AND ni.first_seen_at <= %s
              AND sr.created_at <= %s
            ORDER BY ni.published_at ASC, ni.url ASC
            """,
            (
                coin,
                model_version,
                score_mapping_version,
                window_start,
                as_of_utc,
                as_of_utc,
                as_of_utc,
            ),
        )
        rows = await cursor.fetchall()
        return [_row_to_classification(row) for row in rows]

    async def list_sentiment_records(
        self,
        *,
        coin: str,
        start: datetime,
        end: datetime,
        window_seconds: int,
        model_version: str,
        score_mapping_version: str,
    ) -> list[SentimentRecord]:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        start_utc = require_utc(start, field_name="start")
        end_utc = require_utc(end, field_name="end")
        if end_utc < start_utc:
            raise ValueError("end must not precede start")
        window_start = start_utc - timedelta(seconds=window_seconds)
        cursor = await self._connection.execute(
            """
            SELECT ni.published_at, ni.first_seen_at,
                   sr.news_id, sr.label, sr.confidence, sr.score,
                   sr.model_version, sr.score_mapping_version, sr.created_at
            FROM sentiment_results sr
            JOIN news_items ni ON ni.id = sr.news_id
            WHERE %s = ANY(ni.related_coins)
              AND sr.model_version = %s
              AND sr.score_mapping_version = %s
              AND ni.published_at > %s
              AND ni.published_at <= %s
            ORDER BY ni.published_at ASC, ni.url ASC, sr.news_id ASC
            """,
            (
                coin,
                model_version,
                score_mapping_version,
                window_start,
                end_utc,
            ),
        )
        rows = await cursor.fetchall()
        return [
            SentimentRecord(
                published_at=require_utc(row[0], field_name="published_at"),
                crawled_at=require_utc(row[1], field_name="first_seen_at"),
                classification=_row_to_classification(row[2:]),
            )
            for row in rows
        ]

    async def save_snapshot(self, snapshot: SentimentSnapshot) -> bool:
        cursor = await self._connection.execute(
            """
            INSERT INTO sentiment_snapshots (
                coin, as_of_time, window_seconds, model_version, score_mapping_version,
                item_count, positive_count, neutral_count, negative_count,
                score, label, input_hash, created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (
                coin, as_of_time, window_seconds, model_version, score_mapping_version
            ) DO NOTHING
            RETURNING coin
            """,
            (
                snapshot.coin,
                snapshot.as_of_time,
                snapshot.window_seconds,
                snapshot.model_version,
                snapshot.score_mapping_version,
                snapshot.item_count,
                snapshot.distribution.positive_count,
                snapshot.distribution.neutral_count,
                snapshot.distribution.negative_count,
                snapshot.score,
                snapshot.label,
                snapshot.input_hash,
                snapshot.created_at,
            ),
        )
        return await cursor.fetchone() is not None


def _row_to_classification(row: tuple[object, ...]) -> SentimentClassification:
    news_id, label, confidence, score, model_version, mapping_version, created_at = row
    assert isinstance(news_id, UUID)
    assert label in ("POSITIVE", "NEUTRAL", "NEGATIVE")
    typed_label: SentimentLabel = label
    assert isinstance(confidence, float)
    assert isinstance(score, float)
    assert isinstance(model_version, str)
    assert isinstance(mapping_version, str)
    assert isinstance(created_at, datetime)
    return SentimentClassification(
        news_id=news_id,
        label=typed_label,
        confidence=confidence,
        score=score,
        model_version=model_version,
        score_mapping_version=mapping_version,
        created_at=require_utc(created_at, field_name="created_at"),
    )
