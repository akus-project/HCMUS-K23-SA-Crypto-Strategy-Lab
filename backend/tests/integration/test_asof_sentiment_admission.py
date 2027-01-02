"""PostgreSQL integration tests for optional sentiment search admission."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection
from test_asof_sentiment_experiment import (
    MODEL_A,
    _candles,
    _cleanup,
    _definitions,
    _news_item,
    _registry,
    _save_classification,
    _save_definition,
)

from lab.api import app
from lab.market.persistence import CandleRepository
from lab.news import SentimentRepository


@pytest.mark.asyncio
async def test_sentiment_search_is_gated_while_technical_search_survives_unavailable_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = datetime(2020, 5, 1, tzinfo=UTC)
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
        monkeypatch.delenv("SENTIMENT_SEARCH_APPROVED", raising=False)
        monkeypatch.delenv("SENTIMENT_SEARCH_MAX_CANDIDATES", raising=False)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            base_payload = {
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "seed": 17,
                "initial_equity": 1000,
                "fees_bps": 0,
                "slippage_bps": 0,
                "max_candidates": 1,
                "sentiment_window_seconds": 3600,
            }
            sentiment_payload = {
                **base_payload,
                "strategy_versions": [
                    {
                        "strategy_id": str(definitions["sentiment"].strategy_id),
                        "version": 1,
                    },
                    {
                        "strategy_id": str(definitions["moving_average"].strategy_id),
                        "version": 1,
                    },
                ],
            }
            not_approved = await client.post("/api/search-runs", json=sentiment_payload)
            assert not_approved.status_code == 400
            assert "sentiment_search_not_approved" in not_approved.json()["detail"]

            monkeypatch.setenv("SENTIMENT_SEARCH_APPROVED", "1")
            monkeypatch.setenv("SENTIMENT_SEARCH_MAX_CANDIDATES", "2")
            missing_input = await client.post("/api/search-runs", json=sentiment_payload)
            assert missing_input.status_code == 400
            assert "sentiment_input_unavailable" in missing_input.json()["detail"]

            over_budget = await client.post(
                "/api/search-runs", json={**sentiment_payload, "max_candidates": 3}
            )
            assert over_budget.status_code == 400
            assert "sentiment_search_resource_limit" in over_budget.json()["detail"]

            # Technical-only search does not consult the sentiment model/input at all.
            original_records = SentimentRepository.list_sentiment_records

            async def unavailable_sentiment_records(
                *args: object, **kwargs: object
            ) -> list[object]:
                raise RuntimeError("sentiment model/feed unavailable")

            monkeypatch.setattr(
                SentimentRepository,
                "list_sentiment_records",
                unavailable_sentiment_records,
            )
            technical_payload = {
                **base_payload,
                "strategy_versions": [
                    {
                        "strategy_id": str(definitions["moving_average"].strategy_id),
                        "version": 1,
                    },
                    {
                        "strategy_id": str(definitions["rsi"].strategy_id),
                        "version": 1,
                    },
                ],
            }
            technical = await client.post("/api/search-runs", json=technical_payload)
            assert technical.status_code == 202, technical.text
            run_id = UUID(technical.json()["id"])
            run_ids.append(run_id)
            paused = await client.post(f"/api/search-runs/{run_id}/pause")
            assert paused.status_code == 200

            # With explicit approval and stored versioned classifications, sentiment search
            # admission succeeds without creating a partial experiment.
            monkeypatch.setattr(
                SentimentRepository,
                "list_sentiment_records",
                original_records,
            )
            monkeypatch.setenv("SENTIMENT_MODEL_VERSION", MODEL_A)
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
            admitted = await client.post("/api/search-runs", json=sentiment_payload)
            assert admitted.status_code == 202, admitted.text
            admitted_id = UUID(admitted.json()["id"])
            run_ids.append(admitted_id)
            assert (await client.post(f"/api/search-runs/{admitted_id}/pause")).status_code == 200
    finally:
        _cleanup(start=start, end=end, run_ids=run_ids, news_ids=[item.id])
