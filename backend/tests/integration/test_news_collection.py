"""PostgreSQL integration tests for normalized news collection and isolation."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime

import httpx
import pytest
from psycopg import AsyncConnection
from test_trace_api import create_experiment

from conftest import LIVE_SYNTHETIC_OWNER
from lab.backtest.experiments import ExperimentRepository
from lab.news import (
    NewsCollectionResult,
    NewsCollectionService,
    NewsRepository,
    SecRssNewsProvider,
)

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
