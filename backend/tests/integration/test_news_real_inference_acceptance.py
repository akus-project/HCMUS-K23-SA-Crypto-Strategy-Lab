"""Opt-in acceptance: a collected article classified by the pinned model through the stored API.

Runs only with SENTIMENT_MODEL_CACHE pointing at the approved read-only local cache,
LAB_NEWS_ACCEPTANCE=1 and the `sentiment` extra installed, against a disposable database.
Without them the case is skipped, never passed; it is not part of the default integration suite.
"""

from __future__ import annotations

import importlib.util
import os
from datetime import UTC, datetime

import httpx
import pytest
from psycopg import AsyncConnection

from lab import api
from lab.news import (
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    FinBertSentimentAnalyzer,
    NewsRepository,
    SecRssNewsProvider,
    SentimentRepository,
    map_probabilities_v1,
)
from lab.news.rss import DEFAULT_RSS_USER_AGENT
from lab.news.run_once import run_once

MODEL_CACHE = os.environ.get("SENTIMENT_MODEL_CACHE", "").strip()
if MODEL_CACHE:
    os.environ.setdefault("HF_HOME", MODEL_CACHE)
    os.environ.setdefault("HF_HUB_CACHE", os.path.join(MODEL_CACHE, "hub"))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

pytestmark = pytest.mark.skipif(
    not (
        MODEL_CACHE
        and os.environ.get("LAB_NEWS_ACCEPTANCE") == "1"
        and importlib.util.find_spec("torch") is not None
    ),
    reason=(
        "real sentiment acceptance needs SENTIMENT_MODEL_CACHE, LAB_NEWS_ACCEPTANCE=1, "
        "the sentiment extra and a disposable database"
    ),
)


@pytest.mark.asyncio
async def test_collected_article_reaches_news_window_and_distribution() -> None:
    now = datetime.now(UTC)
    analyzer = FinBertSentimentAnalyzer(local_files_only=True)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        news = NewsRepository(connection)
        sentiment = SentimentRepository(connection)
        async with httpx.AsyncClient(timeout=30) as client:
            provider = SecRssNewsProvider(user_agent=DEFAULT_RSS_USER_AGENT, client=client)
            recorded_pass = await run_once(
                providers=[provider],
                news_store=news,
                sentiment_store=sentiment,
                analyzer=analyzer,
                now=now,
            )
        assert recorded_pass.collection[0].failure_category is None
        assert recorded_pass.collection[0].fetched > 0, "SEC feed returned no article to record"
        assert recorded_pass.classification.failed == 0
        assert recorded_pass.classification.classified >= 1
        assert recorded_pass.classification.failure_categories == ()
        assert analyzer.model_version == FINBERT_MODEL_VERSION

        cursor = await connection.execute(
            """SELECT ni.id::text, ni.url, ni.title, ni.content, ni.published_at,
                      ni.related_coins, sr.label, sr.confidence, sr.score,
                      sr.model_version, sr.score_mapping_version
               FROM news_items ni
               JOIN sentiment_results sr ON sr.news_id = ni.id
               WHERE sr.created_at = %s
                 AND sr.model_version = %s
                 AND sr.score_mapping_version = %s
               ORDER BY cardinality(ni.related_coins) DESC,
                        ni.published_at DESC, ni.url ASC""",
            (now, FINBERT_MODEL_VERSION, SCORE_MAPPING_VERSION),
        )
        recorded_rows = await cursor.fetchall()
        assert len(recorded_rows) == recorded_pass.classification.classified
        assert recorded_rows
        recorded = recorded_rows[0]
        (
            news_id,
            url,
            title,
            content,
            published_at,
            related_coins,
            label,
            confidence,
            score,
            model_version,
            mapping_version,
        ) = recorded
        assert model_version == FINBERT_MODEL_VERSION
        assert mapping_version == SCORE_MAPPING_VERSION

        recomputed = analyzer.analyze(f"{title}\n{content}".strip())
        recomputed_label, recomputed_confidence, recomputed_score = map_probabilities_v1(recomputed)
        assert recomputed_label == label
        assert recomputed_confidence == pytest.approx(confidence)
        assert recomputed_score == pytest.approx(score)

        transport = httpx.ASGITransport(app=api.app, client=("127.0.0.1", 50063))
        window_seconds = max(int((now - published_at).total_seconds()) + 3600, 3600)
        coins = [coin for coin in ("BTCUSDT", "ETHUSDT") if coin in related_coins]
        if coins:
            coin = coins[0]
            params = {"coin": coin, "window": window_seconds}
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as client:
                response = await client.get("/api/news", params={**params, "limit": 100})
                assert response.status_code == 200, response.text
                payload = response.json()
                snapshot_response = await client.get("/api/sentiment", params=params)
                assert snapshot_response.status_code == 200, snapshot_response.text
                distribution_response = await client.get(
                    "/api/sentiment/distribution", params=params
                )
                assert distribution_response.status_code == 200, distribution_response.text
            items = payload["items"]
            recorded_items = [item for item in items if item["id"] == news_id]
            assert len(recorded_items) == 1
            article = recorded_items[0]
            assert article["url"] == url
            assert article["sentiment"]["label"] == label
            assert article["sentiment"]["confidence"] == pytest.approx(confidence)
            assert article["sentiment"]["score"] == pytest.approx(score)
            assert article["sentiment"]["model_version"] == FINBERT_MODEL_VERSION
            assert article["sentiment"]["score_mapping_version"] == SCORE_MAPPING_VERSION

            classified = [item for item in items if item["sentiment"] is not None]
            assert payload["total_count"] == len(items)
            assert payload["unclassified_count"] == len(items) - len(classified)
            assert payload["unclassified_count"] == 0

            label_counts = {
                name: sum(1 for item in classified if item["sentiment"]["label"] == name)
                for name in ("POSITIVE", "NEUTRAL", "NEGATIVE")
            }
            snapshot = snapshot_response.json()
            distribution = distribution_response.json()
            assert snapshot["item_count"] == len(classified)
            assert snapshot["item_count"] == payload["total_count"] - payload["unclassified_count"]
            assert snapshot["model_version"] == FINBERT_MODEL_VERSION
            assert snapshot["score_mapping_version"] == SCORE_MAPPING_VERSION
            assert snapshot["score"] == pytest.approx(
                sum(item["sentiment"]["score"] for item in classified) / len(classified)
            )
            assert distribution["item_count"] == len(classified)
            assert distribution["positive_count"] == label_counts["POSITIVE"]
            assert distribution["neutral_count"] == label_counts["NEUTRAL"]
            assert distribution["negative_count"] == label_counts["NEGATIVE"]
            assert distribution["positive_pct"] == pytest.approx(
                100.0 * label_counts["POSITIVE"] / len(classified)
            )
            assert distribution["neutral_pct"] == pytest.approx(
                100.0 * label_counts["NEUTRAL"] / len(classified)
            )
            assert distribution["negative_pct"] == pytest.approx(
                100.0 * label_counts["NEGATIVE"] / len(classified)
            )
            assert distribution["positive_count"] + distribution["neutral_count"] + distribution[
                "negative_count"
            ] == len(classified)
        else:
            # The live SEC feed can contain only untagged articles (no BTC/ETH keyword).
            # Report both supported News windows honestly as empty while the genuine
            # article classification remains stored and verified above.
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as client:
                for coin in ("BTCUSDT", "ETHUSDT"):
                    params = {"coin": coin, "window": window_seconds}
                    response = await client.get("/api/news", params={**params, "limit": 100})
                    assert response.status_code == 200, response.text
                    payload = response.json()
                    assert payload["items"] == []
                    assert payload["total_count"] == 0
                    assert payload["unclassified_count"] == 0
                    snapshot_response = await client.get("/api/sentiment", params=params)
                    assert snapshot_response.status_code == 200, snapshot_response.text
                    snapshot = snapshot_response.json()
                    assert snapshot["item_count"] == 0
                    assert snapshot["model_version"] == FINBERT_MODEL_VERSION
                    assert snapshot["score_mapping_version"] == SCORE_MAPPING_VERSION
                    distribution_response = await client.get(
                        "/api/sentiment/distribution", params=params
                    )
                    assert distribution_response.status_code == 200, distribution_response.text
                    distribution = distribution_response.json()
                    assert distribution["item_count"] == 0
                    assert distribution["positive_count"] == 0
                    assert distribution["neutral_count"] == 0
                    assert distribution["negative_count"] == 0
