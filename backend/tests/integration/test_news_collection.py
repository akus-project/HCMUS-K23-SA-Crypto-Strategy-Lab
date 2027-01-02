"""PostgreSQL integration tests for normalized news collection and isolation."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from psycopg import AsyncConnection
from test_trace_api import create_experiment

from conftest import LIVE_SYNTHETIC_OWNER
from lab.backtest.experiments import ExperimentRepository
from lab.news import (
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    FixedSentimentAnalyzer,
    NewsCollectionResult,
    NewsCollectionService,
    NewsRepository,
    SecRssNewsProvider,
    SentimentProbabilities,
    SentimentRepository,
)
from lab.news.run_once import OnePassResult, run_once

SYNTHETIC_RSS = b"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
  <channel>
    <title>Synthetic SEC News</title>
    <item>
      <title>SEC Approves Bitcoin Custody Guidance</title>
      <link>https://EXAMPLE.invalid/sec/1#section-a</link>
      <description>Guidance covers BTC custody controls.</description>
      <pubDate>Mon, 14 Dec 2026 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Duplicate Canonical Story</title>
      <link>https://example.invalid/sec/1#section-b</link>
      <description>Should collapse by canonical URL.</description>
      <pubDate>Mon, 14 Dec 2026 09:05:00 GMT</pubDate>
    </item>
    <item>
      <title>SEC Reviews Ethereum Disclosures</title>
      <link>https://example.invalid/sec/2</link>
      <description>ETH disclosure review.</description>
      <pubDate>Mon, 14 Dec 2026 09:10:00 GMT</pubDate>
    </item>
  </channel>
</rss>"""


@pytest.mark.asyncio
async def test_news_repository_persists_deduplicates_and_filters() -> None:
    crawl_time = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, stream=httpx.ByteStream(SYNTHETIC_RSS), request=req)
    )

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repo = NewsRepository(connection)
        async with httpx.AsyncClient(transport=transport) as client:
            service = NewsCollectionService(
                providers=[SecRssNewsProvider(user_agent="csl-it/1.0", client=client)],
                store=repo,
            )
            first_run = await service.collect_once(crawl_time=crawl_time)
            second_run = await service.collect_once(
                crawl_time=datetime(2026, 12, 14, 10, 5, tzinfo=UTC)
            )

        assert first_run[0].fetched == 3
        assert first_run[0].stored == 2
        assert second_run[0].fetched == 3
        assert second_run[0].stored == 0

        btc_items = await repo.list_items(coin="BTCUSDT")
        assert len(btc_items) == 1
        assert btc_items[0].title == "SEC Approves Bitcoin Custody Guidance"
        assert btc_items[0].crawl_time == crawl_time
        assert btc_items[0].related_coins == ("BTCUSDT",)

        eth_items = await repo.list_items(coin="ETHUSDT")
        assert len(eth_items) == 1
        assert eth_items[0].title == "SEC Reviews Ethereum Disclosures"

        await connection.rollback()


@pytest.mark.asyncio
async def test_provider_outage_does_not_block_charts_or_backtests() -> None:
    experiment_id, _ = await create_experiment(owner_id=LIVE_SYNTHETIC_OWNER)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        inputs, _, _ = await ExperimentRepository(connection).get(
            experiment_id, owner_id=LIVE_SYNTHETIC_OWNER
        )

    entered, release = asyncio.Event(), asyncio.Event()

    async def slow_unavailable(request: httpx.Request) -> httpx.Response:
        entered.set()
        await asyncio.wait_for(release.wait(), timeout=20)
        return httpx.Response(503, request=request)

    async def run_news_collection() -> list[NewsCollectionResult]:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            async with httpx.AsyncClient(transport=httpx.MockTransport(slow_unavailable)) as client:
                service = NewsCollectionService(
                    providers=[SecRssNewsProvider(user_agent="csl-it/1.0", client=client)],
                    store=NewsRepository(connection),
                )
                return list(await service.collect_once())

    task = asyncio.create_task(run_news_collection())
    try:
        await asyncio.wait_for(entered.wait(), timeout=5)
        market = {
            "symbol": inputs.symbol,
            "timeframe": inputs.timeframe,
            "start": inputs.dataset_start.isoformat(),
            "end": inputs.dataset_end.isoformat(),
        }
        async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=10) as client:
            chart = await client.get("/api/candles", params=market)
            backtest = await client.post(
                "/api/experiments",
                json={
                    **market,
                    "strategy_definition_id": str(inputs.strategy_definition_id),
                    "strategy_version": inputs.strategy_version,
                    "initial_equity": inputs.initial_equity,
                    "fees_bps": inputs.fees_bps,
                    "slippage_bps": inputs.slippage_bps,
                    "seed": inputs.seed,
                },
            )
        assert not task.done()
        assert chart.status_code == 200, chart.text
        assert backtest.status_code == 200, backtest.text
        assert backtest.json()["metrics"]["trade_count"] > 0
    finally:
        release.set()
        results = await asyncio.wait_for(task, timeout=5)
        assert len(results) == 1
        assert results[0].error is not None


async def _classification_rows(connection: AsyncConnection) -> list[tuple[object, ...]]:
    cursor = await connection.execute(
        """SELECT news_id, label, confidence, score, model_version,
                  score_mapping_version, created_at
           FROM sentiment_results
           ORDER BY news_id, model_version, score_mapping_version"""
    )
    return list(await cursor.fetchall())


async def _duplicate_classification_keys(connection: AsyncConnection) -> int:
    cursor = await connection.execute(
        """SELECT count(*) FROM (
               SELECT 1 FROM sentiment_results
               GROUP BY news_id, model_version, score_mapping_version
               HAVING count(*) > 1
           ) duplicates"""
    )
    row = await cursor.fetchone()
    assert row is not None
    return int(row[0])


@pytest.mark.asyncio
async def test_feed_and_model_outages_preserve_stored_results_during_charts_and_backtests() -> None:
    experiment_id, _ = await create_experiment(owner_id=LIVE_SYNTHETIC_OWNER)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        inputs, _, _ = await ExperimentRepository(connection).get(
            experiment_id, owner_id=LIVE_SYNTHETIC_OWNER
        )
        news = NewsRepository(connection)
        sentiment = SentimentRepository(connection)
        baseline = await _classification_rows(connection)
        market = {
            "symbol": inputs.symbol,
            "timeframe": inputs.timeframe,
            "start": inputs.dataset_start.isoformat(),
            "end": inputs.dataset_end.isoformat(),
        }
        backtest_body = {
            **market,
            "strategy_definition_id": str(inputs.strategy_definition_id),
            "strategy_version": inputs.strategy_version,
            "initial_equity": inputs.initial_equity,
            "fees_bps": inputs.fees_bps,
            "slippage_bps": inputs.slippage_bps,
            "seed": inputs.seed,
        }
        prefix = f"https://example.invalid/issue63-outage/{uuid4()}"

        async def chart_and_backtest(client: httpx.AsyncClient) -> None:
            chart = await client.get("/api/candles", params=market)
            backtest = await client.post("/api/experiments", json=backtest_body)
            assert chart.status_code == 200, chart.text
            assert backtest.status_code == 200, backtest.text
            assert backtest.json()["metrics"]["trade_count"] > 0

        async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=10) as client:
            # 1. Feed outage with a healthy model: the provider failure is reported while
            #    chart reads and a technical backtest still succeed.
            entered, release = asyncio.Event(), asyncio.Event()

            async def unavailable(request: httpx.Request) -> httpx.Response:
                entered.set()
                await asyncio.wait_for(release.wait(), timeout=20)
                return httpx.Response(503, request=request)

            async def feed_outage_pass() -> OnePassResult:
                async with httpx.AsyncClient(transport=httpx.MockTransport(unavailable)) as http:
                    return await run_once(
                        providers=[SecRssNewsProvider(user_agent="csl-it/1.0", client=http)],
                        news_store=news,
                        sentiment_store=sentiment,
                        analyzer=FixedSentimentAnalyzer(),
                        now=datetime.now(UTC),
                    )

            task = asyncio.create_task(feed_outage_pass())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5)
                await chart_and_backtest(client)
            finally:
                release.set()
                feed_pass = await asyncio.wait_for(task, timeout=15)
            assert feed_pass.collection[0].failure_category == "provider_http_status"
            assert feed_pass.status in {"partial", "failed"}
            after_feed_outage = await _classification_rows(connection)
            assert all(row in after_feed_outage for row in baseline)

            # 2. Model outage with a healthy feed: the new article is stored but stays
            #    unclassified while chart reads and a technical backtest still succeed.
            feed = f"""<rss><channel><title>Outage Fixture</title>
<item><title>Bitcoin outage fixture</title><link>{prefix}/one</link>
<description>BTC custody</description>
<pubDate>Mon, 14 Dec 2026 09:00:00 GMT</pubDate></item></channel></rss>""".encode()
            entered, release = asyncio.Event(), asyncio.Event()

            async def slow_healthy_feed(request: httpx.Request) -> httpx.Response:
                entered.set()
                await asyncio.wait_for(release.wait(), timeout=20)
                return httpx.Response(200, stream=httpx.ByteStream(feed), request=request)

            def unavailable_model(text: str) -> SentimentProbabilities:
                raise OSError("model assets are unavailable")

            async def model_outage_pass() -> OnePassResult:
                async with httpx.AsyncClient(
                    transport=httpx.MockTransport(slow_healthy_feed)
                ) as http:
                    return await run_once(
                        providers=[SecRssNewsProvider(user_agent="csl-it/1.0", client=http)],
                        news_store=news,
                        sentiment_store=sentiment,
                        analyzer=FixedSentimentAnalyzer(handler=unavailable_model),
                        now=datetime.now(UTC),
                    )

            task = asyncio.create_task(model_outage_pass())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5)
                await chart_and_backtest(client)
            finally:
                release.set()
                model_pass = await asyncio.wait_for(task, timeout=15)
            assert model_pass.collection[0].stored == 1
            assert model_pass.collection[0].failure_category is None
            assert model_pass.classification.classified == 0
            assert model_pass.classification.failed == model_pass.classification.attempted >= 1
            assert set(model_pass.classification.failure_categories) == {"model_assets_unavailable"}
            assert model_pass.status == "partial"
            cursor = await connection.execute(
                """SELECT count(*) FROM sentiment_results sr
                   JOIN news_items ni ON ni.id = sr.news_id
                   WHERE ni.url = %s""",
                (f"{prefix}/one",),
            )
            assert await cursor.fetchone() == (0,)
            after_model_outage = await _classification_rows(connection)
            assert all(row in after_model_outage for row in baseline)

            # 3. Recovery: a healthy model classifies the pending article exactly once.
            empty_feed = b"<rss><channel><title>Outage Fixture</title></channel></rss>"
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(
                        200, stream=httpx.ByteStream(empty_feed), request=request
                    )
                )
            ) as http:
                recovered = await run_once(
                    providers=[SecRssNewsProvider(user_agent="csl-it/1.0", client=http)],
                    news_store=news,
                    sentiment_store=sentiment,
                    analyzer=FixedSentimentAnalyzer(
                        default=SentimentProbabilities(positive=0.9, neutral=0.05, negative=0.05)
                    ),
                    now=datetime.now(UTC),
                )
            assert recovered.collection[0].fetched == 0
            assert recovered.classification.failed == 0
            assert recovered.classification.classified == recovered.classification.attempted >= 1
            cursor = await connection.execute(
                """SELECT sr.label, sr.confidence, sr.score, sr.model_version,
                          sr.score_mapping_version
                   FROM sentiment_results sr
                   JOIN news_items ni ON ni.id = sr.news_id
                   WHERE ni.url = %s""",
                (f"{prefix}/one",),
            )
            recovered_rows = await cursor.fetchall()
            assert len(recovered_rows) == 1
            label, confidence, score, model_version, mapping_version = recovered_rows[0]
            assert (label, model_version, mapping_version) == (
                "POSITIVE",
                FINBERT_MODEL_VERSION,
                SCORE_MAPPING_VERSION,
            )
            assert confidence == pytest.approx(0.9)
            assert score == pytest.approx(0.85)
            assert await _duplicate_classification_keys(connection) == 0
        await connection.rollback()
