"""PostgreSQL integration tests for normalized news collection and isolation."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from psycopg import AsyncConnection
from test_trace_api import create_experiment

from lab.backtest.experiments import ExperimentRepository
from lab.news import (
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    SEC_PRESS_RELEASES_URL,
    FinBertSentimentAnalyzer,
    FixedSentimentAnalyzer,
    NewsCollectionResult,
    NewsCollectionService,
    NewsRepository,
    SecRssNewsProvider,
    SentimentProbabilities,
)
from lab.news.run_once import MAX_PENDING_BATCH, create_operator_analyzer, execute_pass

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
    experiment_id, _ = await create_experiment()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        inputs, _, _ = await ExperimentRepository(connection).get(experiment_id)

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


def _runtime_rss(prefix: str) -> bytes:
    # Fixture publication times sort before collected articles so the bounded
    # pending batch always includes the fixture on a shared development database.
    return f"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
  <channel>
    <title>Runtime Pass Integration Feed</title>
    <item>
      <title>Runtime pass Bitcoin custody guidance</title>
      <link>{prefix}/one#section-a</link>
      <description>Guidance covers BTC custody controls.</description>
      <pubDate>Sat, 01 Jan 2000 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Runtime pass duplicate canonical story</title>
      <link>{prefix}/one#section-b</link>
      <description>Should collapse by canonical URL.</description>
      <pubDate>Sat, 01 Jan 2000 09:05:00 GMT</pubDate>
    </item>
    <item>
      <title>Runtime pass Ethereum disclosures</title>
      <link>{prefix}/two</link>
      <description>ETH disclosure review.</description>
      <pubDate>Sat, 01 Jan 2000 09:10:00 GMT</pubDate>
    </item>
  </channel>
</rss>""".encode()


async def _stored_rows(connection: AsyncConnection, prefix: str) -> list[tuple[object, ...]]:
    cursor = await connection.execute(
        """SELECT url, first_seen_at, title, related_coins
           FROM news_items WHERE url LIKE %s ORDER BY url""",
        (f"{prefix}%",),
    )
    return list(await cursor.fetchall())


async def _classification_rows(
    connection: AsyncConnection, prefix: str
) -> list[tuple[object, ...]]:
    cursor = await connection.execute(
        """SELECT sr.label, sr.confidence, sr.score, sr.model_version,
                  sr.score_mapping_version, sr.created_at
           FROM sentiment_results sr
           JOIN news_items ni ON ni.id = sr.news_id
           WHERE ni.url LIKE %s ORDER BY ni.url, sr.model_version""",
        (f"{prefix}%",),
    )
    return list(await cursor.fetchall())


async def _classification_fingerprint(connection: AsyncConnection) -> list[tuple[object, ...]]:
    cursor = await connection.execute(
        """SELECT news_id, label, confidence, score, model_version,
                  score_mapping_version, created_at
           FROM sentiment_results ORDER BY news_id, model_version"""
    )
    return list(await cursor.fetchall())


async def _delete_classifications(created_at: Sequence[datetime]) -> None:
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
        await connection.execute(
            "DELETE FROM sentiment_results WHERE created_at = ANY(%s)", (list(created_at),)
        )


async def _delete_fixture(prefix: str) -> None:
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
        await connection.execute(
            """DELETE FROM sentiment_results
               WHERE news_id IN (SELECT id FROM news_items WHERE url LIKE %s)""",
            (f"{prefix}%",),
        )
        await connection.execute("DELETE FROM news_items WHERE url LIKE %s", (f"{prefix}%",))


@pytest.mark.asyncio
async def test_runtime_pass_deduplicates_canonical_urls_and_retains_first_seen() -> None:
    prefix = f"https://example.invalid/runtime-pass/{uuid4()}"
    feed = _runtime_rss(prefix)
    crawl_one = datetime(2030, 1, 1, 10, 0, tzinfo=UTC)
    crawl_two = datetime(2030, 1, 1, 10, 5, tzinfo=UTC)
    requests = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(200, stream=httpx.ByteStream(feed), request=request)

    analyzer = FixedSentimentAnalyzer(
        default=SentimentProbabilities(positive=0.8, neutral=0.1, negative=0.1)
    )
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            provider = SecRssNewsProvider(user_agent="csl-it/1.0", client=client)
            first = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[provider],
                analyzer=analyzer,
                crawl_time=crawl_one,
            )
            second = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[provider],
                analyzer=analyzer,
                crawl_time=crawl_two,
            )

        assert requests == 2
        assert first.status == "collected"
        assert first.fetched == 3
        assert first.stored == 2
        assert first.succeeded is True
        assert first.sentiment.attempted <= MAX_PENDING_BATCH
        assert second.status == "collected"
        assert second.fetched == 3
        assert second.stored == 0
        assert second.sentiment.attempted <= MAX_PENDING_BATCH

        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            stored = await _stored_rows(connection, prefix)
            classifications = await _classification_rows(connection, prefix)
    finally:
        await _delete_classifications((crawl_one, crawl_two))
        await _delete_fixture(prefix)

    assert [row[0] for row in stored] == [f"{prefix}/one", f"{prefix}/two"]
    assert {row[1] for row in stored} == {crawl_one}
    assert stored[0][2] == "Runtime pass Bitcoin custody guidance"
    assert stored[0][3] == ["BTCUSDT"]
    assert stored[1][3] == ["ETHUSDT"]
    assert len(classifications) == 2
    for row in classifications:
        assert row[0] == "POSITIVE"
        assert row[1] == pytest.approx(0.8)
        assert row[2] == pytest.approx(0.7)
        assert row[3] == FINBERT_MODEL_VERSION
        assert row[4] == SCORE_MAPPING_VERSION
        assert row[5] == crawl_one


@pytest.mark.asyncio
async def test_runtime_pass_distinguishes_empty_feed_from_provider_failure() -> None:
    crawl_time = datetime(2030, 1, 2, 10, 0, tzinfo=UTC)
    empty_feed = (
        b'<?xml version="1.0" encoding="UTF-8" ?><rss version="2.0"><channel>'
        b"<title>Runtime Pass Empty Feed</title></channel></rss>"
    )
    empty_transport = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=httpx.ByteStream(empty_feed), request=request)
    )
    failing_transport = httpx.MockTransport(lambda request: httpx.Response(503, request=request))
    analyzer = FixedSentimentAnalyzer()

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        fingerprint_before = await _classification_fingerprint(connection)
    try:
        async with httpx.AsyncClient(transport=empty_transport) as client:
            empty = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[SecRssNewsProvider(user_agent="csl-it/1.0", client=client)],
                analyzer=analyzer,
                crawl_time=crawl_time,
            )
        async with httpx.AsyncClient(transport=failing_transport) as client:
            failed = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[SecRssNewsProvider(user_agent="csl-it/1.0", client=client)],
                analyzer=analyzer,
                crawl_time=crawl_time,
            )
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            fingerprint_after = await _classification_fingerprint(connection)
    finally:
        await _delete_classifications((crawl_time,))

    assert empty.status == "empty"
    assert empty.fetched == 0
    assert empty.stored == 0
    assert empty.succeeded is True
    assert empty.to_report()["providers"] == [
        {"provider": "sec_rss", "fetched": 0, "stored": 0, "failure_category": None}
    ]
    assert failed.status == "failed"
    assert failed.fetched == 0
    assert failed.stored == 0
    assert failed.succeeded is False
    serialized = json.dumps(failed.to_report(), sort_keys=True)
    assert failed.to_report()["providers"] == [
        {
            "provider": "sec_rss",
            "fetched": 0,
            "stored": 0,
            "failure_category": "provider_http_status",
        }
    ]
    assert "503" not in serialized
    assert SEC_PRESS_RELEASES_URL not in serialized
    assert all(row in fingerprint_after for row in fingerprint_before)


@pytest.mark.asyncio
async def test_runtime_pass_commits_collection_before_model_failure_and_retries_once() -> None:
    prefix = f"https://example.invalid/runtime-pass/{uuid4()}"
    feed = _runtime_rss(prefix)
    crawl_one = datetime(2030, 1, 3, 10, 0, tzinfo=UTC)
    crawl_two = datetime(2030, 1, 3, 10, 5, tzinfo=UTC)
    crawl_three = datetime(2030, 1, 3, 10, 10, tzinfo=UTC)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=httpx.ByteStream(feed), request=request)
    )

    def missing_assets(text: str) -> SentimentProbabilities:
        raise OSError("model assets are unavailable")

    working = FixedSentimentAnalyzer(
        default=SentimentProbabilities(positive=0.9, neutral=0.05, negative=0.05)
    )
    try:
        async with httpx.AsyncClient(transport=transport) as client:
            provider = SecRssNewsProvider(user_agent="csl-it/1.0", client=client)
            failed = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[provider],
                analyzer=FixedSentimentAnalyzer(handler=missing_assets),
                crawl_time=crawl_one,
            )
            async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
                unclassified = await _classification_rows(connection, prefix)
                stored = await _stored_rows(connection, prefix)
            recovered = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[provider],
                analyzer=working,
                crawl_time=crawl_two,
            )
            repeated = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[provider],
                analyzer=working,
                crawl_time=crawl_three,
            )

        assert failed.status == "collected"
        assert failed.fetched == 3
        assert failed.stored == 2
        assert failed.classified == 0
        assert failed.unclassified == failed.sentiment.attempted > 0
        assert set(failed.sentiment.failure_categories) == {"model_assets_unavailable"}
        assert len(failed.sentiment.failure_categories) == failed.sentiment.failed
        assert failed.succeeded is False
        assert len(stored) == 2
        assert unclassified == []

        assert recovered.stored == 0
        assert recovered.sentiment.failed == 0
        assert recovered.classified >= 2
        assert recovered.succeeded is True
        assert repeated.stored == 0

        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            classifications = await _classification_rows(connection, prefix)
    finally:
        await _delete_classifications((crawl_one, crawl_two, crawl_three))
        await _delete_fixture(prefix)

    assert len(classifications) == 2
    for row in classifications:
        assert row[0] == "POSITIVE"
        assert row[1] == pytest.approx(0.9)
        assert row[2] == pytest.approx(0.85)
        assert row[3] == FINBERT_MODEL_VERSION
        assert row[4] == SCORE_MAPPING_VERSION
        assert row[5] == crawl_two


@pytest.mark.asyncio
async def test_operator_analyzer_wiring_stores_nothing_without_model_assets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    prefix = f"https://example.invalid/runtime-pass/{uuid4()}"
    feed = _runtime_rss(prefix)
    crawl_one = datetime(2030, 1, 4, 10, 0, tzinfo=UTC)
    crawl_two = datetime(2030, 1, 4, 10, 5, tzinfo=UTC)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=httpx.ByteStream(feed), request=request)
    )
    analyzer = create_operator_analyzer()
    assert isinstance(analyzer, FinBertSentimentAnalyzer)
    try:
        async with httpx.AsyncClient(transport=transport) as client:
            provider = SecRssNewsProvider(user_agent="csl-it/1.0", client=client)
            blocked = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[provider],
                analyzer=analyzer,
                crawl_time=crawl_one,
            )
            repeated = await execute_pass(
                dsn=os.environ["DATABASE_URL"],
                providers=[provider],
                analyzer=analyzer,
                crawl_time=crawl_two,
            )

        assert blocked.status == "collected"
        assert blocked.stored == 2
        assert blocked.sentiment.attempted <= MAX_PENDING_BATCH
        assert blocked.classified == 0
        assert blocked.unclassified == blocked.sentiment.attempted > 0
        assert set(blocked.sentiment.failure_categories) <= {
            "model_runtime_missing",
            "model_assets_unavailable",
        }
        assert blocked.succeeded is False
        assert repeated.stored == 0
        assert repeated.classified == 0
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            assert await _classification_rows(connection, prefix) == []
    finally:
        await _delete_classifications((crawl_one, crawl_two))
        await _delete_fixture(prefix)
