"""Local SEC tool checks using a disposable database and a synthetic feed."""

import asyncio
import os
from datetime import UTC, datetime
from threading import Event

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection
from sec_news.ingest import ingest_once, main, parse_rss
from test_trace_api import create_experiment

from conftest import LIVE_SYNTHETIC_OWNER
from lab.backtest.experiments import ExperimentRepository

FEED = b"""<rss><channel><title>Synthetic SEC fixture</title>
<item><title>First</title><link>https://EXAMPLE.invalid/a#one</link>
<pubDate>Sat, 12 Dec 2026 11:50:00 GMT</pubDate></item>
<item><title>Duplicate</title><link>https://example.invalid/a#two</link>
<pubDate>Sat, 12 Dec 2026 11:51:00 GMT</pubDate></item>
</channel></rss>"""


def test_parse_only_metadata_and_normalize_links() -> None:
    items = parse_rss(FEED, datetime(2026, 12, 12, 12, tzinfo=UTC))
    assert len(items) == 2
    assert items[0].url == items[1].url == "https://example.invalid/a"
    assert items[0].published_at == datetime(2026, 12, 12, 11, 50, tzinfo=UTC)
    assert items[0].title == "First"


@pytest.mark.parametrize(
    "data",
    [
        b"<rss><channel><item /></channel></rss>",
        b"<rss><channel><title>Source</title><item>"
        b"<title>Missing link</title></item></channel></rss>",
        FEED.replace(b"Sat, 12 Dec 2026 11:50:00 GMT", b"invalid"),
        FEED.replace(b"https://example.invalid/a#two", b"javascript:alert(1)"),
    ],
)
def test_invalid_metadata_is_rejected(data: bytes) -> None:
    with pytest.raises(ValueError):
        parse_rss(data, datetime(2026, 12, 12, 12, tzinfo=UTC))


def test_cli_requires_nonempty_user_agent() -> None:
    with pytest.raises(SystemExit) as failure:
        main(["--user-agent", " "])
    assert failure.value.code == 2


def test_mock_ingestion_deduplicates_and_retains_first_seen() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        with httpx.Client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, stream=httpx.ByteStream(FEED), request=req)
            )
        ) as client:
            assert ingest_once(client, connection) == 2
            first = connection.execute(
                "SELECT title, first_seen_at FROM news_items WHERE source = %s",
                ("Synthetic SEC fixture",),
            ).fetchall()
            assert ingest_once(client, connection) == 2
            second = connection.execute(
                "SELECT title, first_seen_at FROM news_items WHERE source = %s",
                ("Synthetic SEC fixture",),
            ).fetchall()
        assert len(first) == 1
        assert first[0][0] == "First"
        assert second == first
        connection.rollback()


@pytest.mark.parametrize("status,body", [(503, b""), (200, b"x" * (2 * 1024 * 1024 + 1))])
def test_feed_failure_does_not_insert(status: int, body: bytes) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        with httpx.Client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(status, stream=httpx.ByteStream(body), request=req)
            )
        ) as client:
            with pytest.raises((httpx.HTTPStatusError, ValueError)):
                ingest_once(client, connection)
        assert connection.execute(
            "SELECT count(*) FROM news_items WHERE source = %s", ("Synthetic SEC fixture",)
        ).fetchone() == (0,)
        connection.rollback()


@pytest.mark.asyncio
async def test_in_flight_outage_does_not_block_chart_or_backtest() -> None:
    experiment_id, _ = await create_experiment(owner_id=LIVE_SYNTHETIC_OWNER)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        inputs, _, _ = await ExperimentRepository(connection).get(
            experiment_id, owner_id=LIVE_SYNTHETIC_OWNER
        )
    entered, release = Event(), Event()

    def unavailable(request: httpx.Request) -> httpx.Response:
        entered.set()
        if not release.wait(20):
            raise TimeoutError("mock feed was not released")
        return httpx.Response(503, request=request)

    def run_ingestion() -> None:
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            with httpx.Client(transport=httpx.MockTransport(unavailable)) as client:
                ingest_once(client, connection)

    task = asyncio.create_task(asyncio.to_thread(run_ingestion))
    try:
        assert await asyncio.to_thread(entered.wait, 5)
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
        with pytest.raises(httpx.HTTPStatusError):
            await asyncio.wait_for(task, timeout=5)
