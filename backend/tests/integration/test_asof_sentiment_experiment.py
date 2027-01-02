"""PostgreSQL integration tests for as-of sentiment experiments and search admission."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection

from conftest import SYNTHETIC_OWNER
from lab.api import app
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.news import (
    NormalizedNewsItem,
    SentimentClassification,
    SentimentRepository,
    deterministic_news_id,
)
from lab.news.sentiment import SCORE_MAPPING_VERSION
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository

MODEL_A = "offline-asof-model@a"
MODEL_B = "offline-asof-model@b"


def _candles(start: datetime) -> list[Candle]:
    return [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(100 + index),
            Decimal(101 + index),
            Decimal(99 + index),
            Decimal(100 + index),
            Decimal("2"),
            True,
        )
        for index in range(6)
    ]


def _news_item(prefix: str, *, published_at: datetime, crawled_at: datetime) -> NormalizedNewsItem:
    url = f"https://example.invalid/asof-sentiment/{prefix}"
    source = "As-of Sentiment Fixture"
    return NormalizedNewsItem(
        id=deterministic_news_id(source, url),
        source=source,
        url=url,
        title="Bitcoin sentiment fixture",
        content="BTC market news",
        published_at=published_at,
        crawl_time=crawled_at,
        related_coins=("BTCUSDT",),
    )


def _definitions(registry: object) -> dict[str, StrategyDefinition]:
    return {
        "sentiment": StrategyDefinition(
            uuid4(),
            1,
            "sentiment",
            f"Sentiment {uuid4()}",
            "sentiment",
            {"positive_threshold": 0.2, "negative_threshold": -0.2},
            registry.parameter_schema("sentiment"),  # type: ignore[attr-defined]
        ),
        "moving_average": StrategyDefinition(
            uuid4(),
            1,
            "moving_average",
            f"MA {uuid4()}",
            "technical",
            {"fast_window": 1, "slow_window": 2},
            registry.parameter_schema("moving_average"),  # type: ignore[attr-defined]
        ),
        "rsi": StrategyDefinition(
            uuid4(),
            1,
            "rsi",
            f"RSI {uuid4()}",
            "technical",
            {"period": 2},
            registry.parameter_schema("rsi"),  # type: ignore[attr-defined]
        ),
    }


def _registry() -> object:
    from lab.news import register_sentiment_strategy

    registry = create_default_registry()
    register_sentiment_strategy(registry)
    return registry


async def _save_definition(definition: StrategyDefinition) -> None:
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        await StrategyDefinitionRepository(connection, owner_id=SYNTHETIC_OWNER).add(definition)


async def _save_classification(
    item: NormalizedNewsItem,
    *,
    model_version: str,
    score: float,
    label: str,
    created_at: datetime,
) -> None:
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        await SentimentRepository(connection).save_classification(
            SentimentClassification(
                news_id=item.id,
                label=label,  # type: ignore[arg-type]
                confidence=0.9,
                score=score,
                model_version=model_version,
                score_mapping_version=SCORE_MAPPING_VERSION,
                created_at=created_at,
            )
        )


def _cleanup(
    *,
    start: datetime,
    end: datetime,
    run_ids: list[UUID],
    news_ids: list[UUID],
) -> None:
    with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
        if run_ids:
            admin.execute("DELETE FROM result_outbox WHERE run_id = ANY(%s)", (run_ids,))
        for run_id in run_ids:
            admin.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
        admin.execute(
            "DELETE FROM leaderboard_entries WHERE owner_id = %s AND dataset_start = %s",
            (SYNTHETIC_OWNER, start),
        )
        admin.execute(
            "DELETE FROM context_revisions WHERE owner_id = %s AND dataset_start = %s",
            (SYNTHETIC_OWNER, start),
        )
        admin.execute(
            """
            DELETE FROM result_outbox
            WHERE experiment_id IN (
                SELECT id FROM experiments WHERE owner_id = %s AND dataset_start = %s
            )
            """,
            (SYNTHETIC_OWNER, start),
        )
        admin.execute(
            """
            DELETE FROM trades
            WHERE experiment_id IN (
                SELECT id FROM experiments WHERE owner_id = %s AND dataset_start = %s
            )
            """,
            (SYNTHETIC_OWNER, start),
        )
        admin.execute(
            "DELETE FROM experiments WHERE owner_id = %s AND dataset_start = %s",
            (SYNTHETIC_OWNER, start),
        )
        if news_ids:
            admin.execute("DELETE FROM sentiment_results WHERE news_id = ANY(%s)", (news_ids,))
            admin.execute("DELETE FROM news_items WHERE id = ANY(%s)", (news_ids,))
        admin.execute(
            "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
            "AND open_time >= %s AND open_time <= %s",
            (start, end),
        )


@pytest.mark.asyncio
async def test_sentiment_experiment_provenance_and_changed_model_do_not_rebind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = datetime(2020, 4, 1, tzinfo=UTC)
    candles = _candles(start)
    end = candles[-1].open_time
    registry = _registry()
    definitions = _definitions(registry)
    item = _news_item(
        f"{uuid4()}",
        published_at=start + timedelta(seconds=30),
        crawled_at=start + timedelta(seconds=40),
    )
    run_ids: list[UUID] = []
    try:
        for definition in definitions.values():
            await _save_definition(definition)
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            repository = CandleRepository(connection)
            for candle in candles:
                repository.upsert(candle)
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            from lab.news import NewsRepository

            await NewsRepository(connection).save_items([item])
        await _save_classification(
            item,
            model_version=MODEL_A,
            score=0.8,
            label="POSITIVE",
            created_at=start + timedelta(seconds=50),
        )
        monkeypatch.setenv("SENTIMENT_MODEL_VERSION", MODEL_A)
        payload = {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "start": start.isoformat(),
            "end": end.isoformat(),
            "strategy_definition_id": str(definitions["sentiment"].strategy_id),
            "strategy_version": 1,
            "initial_equity": 1000,
            "fees_bps": 0,
            "slippage_bps": 0,
            "seed": None,
            "sentiment_window_seconds": 3600,
        }
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            first = await client.post("/api/experiments", json=payload)
            assert first.status_code == 200, first.text
            first_id = UUID(first.json()["id"])
            first_metrics = first.json()["metrics"]
            detail_a = await client.get(f"/api/experiments/{first_id}")
            assert detail_a.status_code == 200
            provenance_a = detail_a.json()["inputs"]["provenance"]["sentiment"]
            assert provenance_a["window_seconds"] == 3600
            assert provenance_a["model_version"] == MODEL_A
            assert provenance_a["score_mapping_version"] == SCORE_MAPPING_VERSION
            assert provenance_a["decision_count"] == len(candles) - 1
            assert provenance_a["available"] is True
            assert provenance_a["available_decision_count"] == len(candles) - 1
            assert len(provenance_a["input_hash"]) == 64
            assert (
                provenance_a["decisions"][0]["as_of_time"]
                == (start + timedelta(minutes=1)).isoformat()
            )
            assert provenance_a["decisions"][0]["available"] is True
            assert provenance_a["decisions"][0]["model_version"] == MODEL_A
            trades_a = (await client.get(f"/api/experiments/{first_id}/trades")).json()
            assert trades_a

            # A later classification and another model version do not rebind the old result.
            await _save_classification(
                item,
                model_version=MODEL_B,
                score=-0.8,
                label="NEGATIVE",
                created_at=start + timedelta(seconds=55),
            )
            monkeypatch.setenv("SENTIMENT_MODEL_VERSION", MODEL_B)
            unchanged = await client.get(f"/api/experiments/{first_id}")
            assert unchanged.status_code == 200
            assert unchanged.json()["metrics"] == first_metrics
            assert unchanged.json()["inputs"]["provenance"]["sentiment"] == provenance_a
            assert (await client.get(f"/api/experiments/{first_id}/trades")).json() == trades_a

            second = await client.post("/api/experiments", json=payload)
            assert second.status_code == 200, second.text
            second_id = UUID(second.json()["id"])
            assert second_id != first_id
            detail_b = await client.get(f"/api/experiments/{second_id}")
            provenance_b = detail_b.json()["inputs"]["provenance"]["sentiment"]
            assert provenance_b["model_version"] == MODEL_B
            assert provenance_b["input_hash"] != provenance_a["input_hash"]
            assert provenance_b["decisions"][0]["available"] is True
            assert provenance_b["decisions"][0]["score"] == pytest.approx(-0.8)
            assert detail_b.json()["metrics"] != first_metrics
    finally:
        _cleanup(start=start, end=end, run_ids=run_ids, news_ids=[item.id])
