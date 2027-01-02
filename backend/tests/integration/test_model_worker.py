"""PostgreSQL and process acceptance for isolated leased model classification."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection
from test_trace_api import create_experiment

from conftest import LIVE_SYNTHETIC_OWNER
from lab.backtest.experiments import ExperimentRepository
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.news import (
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    FixedSentimentAnalyzer,
    NewsCollectionService,
    NewsRepository,
    NormalizedNewsItem,
    SecRssNewsProvider,
    SentimentClassification,
    SentimentProbabilities,
    SentimentRepository,
    deterministic_news_id,
)
from lab.news.classification import (
    ModelClassificationWorker,
    PostgresClassificationJobQueue,
)

DATABASE_URL = os.environ["DATABASE_URL"]
MIGRATION_DATABASE_URL = os.environ["MIGRATION_DATABASE_URL"]
T = datetime(2027, 1, 2, 10, 0, tzinfo=UTC)
MAPPING = SCORE_MAPPING_VERSION


def _item(prefix: str, index: int, *, published: datetime) -> NormalizedNewsItem:
    url = f"{prefix}/{index}"
    return NormalizedNewsItem(
        id=deterministic_news_id("Issue 81 fixture", url),
        source="Issue 81 fixture",
        url=url,
        title=f"Bitcoin classification fixture {index}",
        content="BTC custody disclosure",
        published_at=published,
        crawl_time=published,
        related_coins=("BTCUSDT",),
    )


async def _admin_cleanup(
    *,
    prefix: str,
    model_version: str,
    run_id: UUID | None = None,
    candle_ranges: list[tuple[str, str, datetime, datetime]] | None = None,
) -> None:
    async with await AsyncConnection.connect(MIGRATION_DATABASE_URL, autocommit=True) as admin:
        await admin.execute(
            """
            DELETE FROM classification_jobs
            WHERE model_version = %s
              AND news_id IN (SELECT id FROM news_items WHERE url LIKE %s)
            """,
            (model_version, f"{prefix}%"),
        )
        await admin.execute(
            """
            DELETE FROM sentiment_results
            WHERE news_id IN (SELECT id FROM news_items WHERE url LIKE %s)
            """,
            (f"{prefix}%",),
        )
        await admin.execute("DELETE FROM news_items WHERE url LIKE %s", (f"{prefix}%",))
        if run_id is not None:
            await admin.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
        for symbol, timeframe, start, end in candle_ranges or []:
            await admin.execute(
                """
                DELETE FROM candles
                WHERE symbol = %s AND timeframe = %s AND open_time BETWEEN %s AND %s
                """,
                (symbol, timeframe, start, end),
            )


async def _wait_until(
    predicate: Callable[[], Awaitable[bool]], *, timeout: float, message: str
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if await predicate():
            return
        await asyncio.sleep(0.05)
    pytest.fail(message)


async def _terminate(process: asyncio.subprocess.Process) -> tuple[bytes, bytes]:
    if process.returncode is not None:
        return b"", b""
    process.kill()
    return await process.communicate()


@pytest.mark.asyncio
async def test_leased_classification_reclaims_expired_work_without_duplicate_predictions() -> None:
    model_version = FINBERT_MODEL_VERSION
    prefix = f"https://example.invalid/issue81/lease/{uuid4()}"
    items = [_item(prefix, index, published=T + timedelta(minutes=index)) for index in range(3)]
    try:
        async with await AsyncConnection.connect(DATABASE_URL) as connection:
            assert await NewsRepository(connection).save_items(items) == 3
            await connection.commit()
        async with (
            await AsyncConnection.connect(DATABASE_URL) as connection_a,
            await AsyncConnection.connect(DATABASE_URL) as connection_b,
        ):
            queue_a = PostgresClassificationJobQueue(connection_a)
            queue_b = PostgresClassificationJobQueue(connection_b)
            assert (
                await queue_a.enqueue_pending(
                    model_version=model_version,
                    score_mapping_version=MAPPING,
                    limit=1,
                    now=T,
                )
                == 1
            )
            first = await queue_a.claim_next(
                "worker-a",
                model_version=model_version,
                score_mapping_version=MAPPING,
                now=T,
            )
            assert first is not None
            assert first.news_id == items[0].id
            assert (first.attempts, first.lease_generation) == (1, 1)

            reclaimed = await queue_b.claim_next(
                "worker-b",
                model_version=model_version,
                score_mapping_version=MAPPING,
                now=T + timedelta(seconds=31),
            )
            assert reclaimed is not None
            assert reclaimed.id == first.id
            assert (reclaimed.attempts, reclaimed.lease_generation) == (2, 2)

            stale = SentimentClassification(
                news_id=items[0].id,
                label="NEGATIVE",
                confidence=0.8,
                score=-0.7,
                model_version=model_version,
                score_mapping_version=MAPPING,
                created_at=T + timedelta(seconds=32),
            )
            assert (
                await queue_a.complete(
                    first.id,
                    worker_id="worker-a",
                    lease_generation=first.lease_generation,
                    classification=stale,
                    now=T + timedelta(seconds=32),
                )
                == "lease_lost"
            )
            fresh = SentimentClassification(
                news_id=items[0].id,
                label="POSITIVE",
                confidence=0.9,
                score=0.85,
                model_version=model_version,
                score_mapping_version=MAPPING,
                created_at=T + timedelta(seconds=32),
            )
            assert (
                await queue_b.complete(
                    reclaimed.id,
                    worker_id="worker-b",
                    lease_generation=reclaimed.lease_generation,
                    classification=fresh,
                    now=T + timedelta(seconds=32),
                )
                == "classified"
            )

            assert (
                await queue_b.enqueue_pending(
                    model_version=model_version,
                    score_mapping_version=MAPPING,
                    limit=1,
                    now=T + timedelta(seconds=33),
                )
                == 1
            )
            duplicate_job = await queue_b.claim_next(
                "worker-b",
                model_version=model_version,
                score_mapping_version=MAPPING,
                now=T + timedelta(seconds=33),
            )
            assert duplicate_job is not None
            assert duplicate_job.news_id == items[1].id
            existing = SentimentClassification(
                news_id=items[1].id,
                label="NEGATIVE",
                confidence=0.75,
                score=-0.6,
                model_version=model_version,
                score_mapping_version=MAPPING,
                created_at=T + timedelta(seconds=33),
            )
            assert await SentimentRepository(connection_a).save_classification(existing)
            await connection_a.commit()
            conflicting = SentimentClassification(
                news_id=items[1].id,
                label="POSITIVE",
                confidence=0.99,
                score=0.99,
                model_version=model_version,
                score_mapping_version=MAPPING,
                created_at=T + timedelta(seconds=34),
            )
            assert (
                await queue_b.complete(
                    duplicate_job.id,
                    worker_id="worker-b",
                    lease_generation=duplicate_job.lease_generation,
                    classification=conflicting,
                    now=T + timedelta(seconds=34),
                )
                == "duplicate"
            )
            assert (
                await queue_b.enqueue_pending(
                    model_version=model_version,
                    score_mapping_version=MAPPING,
                    limit=1,
                    now=T + timedelta(seconds=35),
                )
                == 1
            )
            backlog = await queue_b.backlog(
                model_version=model_version,
                score_mapping_version=MAPPING,
                now=T + timedelta(seconds=36),
            )
            assert backlog.jobs == {"queued": 1, "running": 0, "succeeded": 2, "failed": 0}
            assert backlog.unclassified == 1
            assert backlog.oldest_ready_seconds >= 1

            cursor = await connection_b.execute(
                """
                SELECT sr.news_id, sr.label, sr.confidence, sr.score
                FROM sentiment_results AS sr
                JOIN news_items AS ni ON ni.id = sr.news_id
                WHERE ni.url LIKE %s
                ORDER BY ni.url
                """,
                (f"{prefix}%",),
            )
            rows = await cursor.fetchall()
            assert rows == [
                (items[0].id, "POSITIVE", 0.9, pytest.approx(0.85)),
                (items[1].id, "NEGATIVE", 0.75, pytest.approx(-0.6)),
            ]
            cursor = await connection_b.execute(
                "SELECT count(*) FROM sentiment_results WHERE news_id = %s",
                (items[2].id,),
            )
            assert await cursor.fetchone() == (0,)
    finally:
        await _admin_cleanup(prefix=prefix, model_version=model_version)


@pytest.mark.asyncio
async def test_unavailable_model_retries_with_bounded_failures_and_no_neutral_substitute() -> None:
    model_version = FINBERT_MODEL_VERSION
    prefix = f"https://example.invalid/issue81/unavailable/{uuid4()}"
    item = _item(prefix, 0, published=T)
    try:
        async with await AsyncConnection.connect(DATABASE_URL) as connection:
            assert await NewsRepository(connection).save_items([item]) == 1
            await connection.commit()
            queue = PostgresClassificationJobQueue(
                connection,
                max_attempts=3,
                retry_delays={1: 5, 2: 30},
                failed_retry_delay_seconds=300,
            )

            def unavailable(text: str) -> SentimentProbabilities:
                raise OSError("local model assets are unavailable")

            failing = ModelClassificationWorker(
                queue=queue,
                analyzer=FixedSentimentAnalyzer(handler=unavailable, model_version=model_version),
                worker_id="worker-failing",
                batch_limit=5,
            )
            first = await failing.run_cycle(now=T)
            assert (first.enqueued, first.attempted, first.classified, first.failed) == (1, 1, 0, 1)
            assert first.failure_categories == ("model_assets_unavailable",)
            assert first.backlog.unclassified == 1
            assert first.backlog.jobs == {"queued": 1, "running": 0, "succeeded": 0, "failed": 0}
            assert first.backlog.failure_categories == {"model_assets_unavailable": 1}

            second = await failing.run_cycle(now=T + timedelta(seconds=5))
            assert (second.attempted, second.failed) == (1, 1)
            third = await failing.run_cycle(now=T + timedelta(seconds=35))
            assert (third.attempted, third.failed) == (1, 1)
            assert third.backlog.jobs["failed"] == 1
            assert third.backlog.unclassified == 1

            cursor = await connection.execute(
                """
                SELECT sr.label FROM sentiment_results AS sr
                JOIN news_items AS ni ON ni.id = sr.news_id
                WHERE ni.url LIKE %s
                """,
                (f"{prefix}%",),
            )
            assert await cursor.fetchall() == []
            await connection.commit()

            healthy = ModelClassificationWorker(
                queue=queue,
                analyzer=FixedSentimentAnalyzer(
                    model_version=model_version,
                    default=SentimentProbabilities(positive=0.9, neutral=0.05, negative=0.05),
                ),
                worker_id="worker-healthy",
                batch_limit=5,
            )
            recovered = await healthy.run_cycle(now=T + timedelta(seconds=400))
            assert (recovered.attempted, recovered.classified, recovered.failed) == (1, 1, 0)
            assert recovered.backlog.unclassified == 0
            assert recovered.backlog.jobs == {
                "queued": 0,
                "running": 0,
                "succeeded": 1,
                "failed": 0,
            }
            cursor = await connection.execute(
                """
                SELECT sr.label, sr.confidence, sr.score, sr.model_version,
                       sr.score_mapping_version
                FROM sentiment_results AS sr
                JOIN news_items AS ni ON ni.id = sr.news_id
                WHERE ni.url LIKE %s
                """,
                (f"{prefix}%",),
            )
            assert await cursor.fetchall() == [
                ("POSITIVE", 0.9, pytest.approx(0.85), model_version, MAPPING)
            ]
    finally:
        await _admin_cleanup(prefix=prefix, model_version=model_version)


def test_model_worker_probe_without_running_process_or_database_configuration() -> None:
    environment = os.environ.copy()
    environment.pop("DATABASE_URL", None)
    result = subprocess.run(
        [sys.executable, "-m", "lab.model_worker", "--check"],
        env=environment,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == 1
    assert "Traceback" not in result.stderr


@pytest.mark.asyncio
async def test_killed_model_process_reclaims_while_provider_outage_charts_and_research_continue(
    tmp_path: Path,
) -> None:
    model_version = FINBERT_MODEL_VERSION
    prefix = f"https://example.invalid/issue81/process/{uuid4()}"
    items = [_item(prefix, index, published=T + timedelta(minutes=index)) for index in range(3)]
    candle_start = datetime(2036, 1, 1, tzinfo=UTC)
    candle_ranges = [
        ("ETHUSDT", "1m", candle_start, candle_start + timedelta(minutes=4)),
        ("BTCUSDT", "5m", candle_start, candle_start + timedelta(minutes=20)),
        ("ETHUSDT", "5m", candle_start, candle_start + timedelta(minutes=20)),
    ]
    run_id: UUID | None = None
    processes: list[asyncio.subprocess.Process] = []
    marker = tmp_path / "model-entered.txt"
    try:
        experiment_id, experiment_candles = await create_experiment(owner_id=LIVE_SYNTHETIC_OWNER)
        async with await AsyncConnection.connect(DATABASE_URL) as connection:
            inputs, _, _ = await ExperimentRepository(connection).get(
                experiment_id, owner_id=LIVE_SYNTHETIC_OWNER
            )
        with psycopg.connect(DATABASE_URL) as connection:
            candles = CandleRepository(connection)
            for symbol, timeframe, start, _end in candle_ranges:
                step = timedelta(minutes=1 if timeframe == "1m" else 5)
                for index in range(5):
                    candles.upsert(
                        Candle(
                            symbol,
                            timeframe,
                            start + step * index,
                            Decimal("100"),
                            Decimal("101"),
                            Decimal("99"),
                            Decimal("100"),
                            Decimal("1"),
                            True,
                        )
                    )
        async with await AsyncConnection.connect(DATABASE_URL) as connection:
            assert await NewsRepository(connection).save_items(items) == 3
            await connection.commit()

        script = str(Path(__file__).with_name("model_worker_fixture.py"))
        model_environment = {
            **os.environ,
            "DATABASE_URL": os.environ.get("MODEL_DATABASE_URL", DATABASE_URL),
            "LAB_WORKLOAD_ROLE": "model",
        }
        blocking = await asyncio.create_subprocess_exec(
            sys.executable,
            script,
            model_version,
            "blocking",
            str(marker),
            env=model_environment,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        processes.append(blocking)

        async with await AsyncConnection.connect(MIGRATION_DATABASE_URL, autocommit=True) as admin:

            async def job_state() -> tuple[int, int, str] | None:
                cursor = await admin.execute(
                    """
                    SELECT attempts, lease_generation, state
                    FROM classification_jobs
                    WHERE model_version = %s
                    ORDER BY created_at, id
                    LIMIT 1
                    """,
                    (model_version,),
                )
                row = await cursor.fetchone()
                return None if row is None else (int(row[0]), int(row[1]), str(row[2]))

            await _wait_until(
                lambda: _marker_and_running(marker, admin, model_version),
                timeout=15,
                message="blocking model worker never claimed a job",
            )
            assert await job_state() == (1, 1, "running")
            blocking.kill()
            await blocking.wait()
            assert await job_state() == (1, 1, "running")

            entered, release = asyncio.Event(), asyncio.Event()

            async def slow_timeout(request: httpx.Request) -> httpx.Response:
                entered.set()
                await asyncio.wait_for(release.wait(), timeout=20)
                raise httpx.ReadTimeout("fixture provider timeout", request=request)

            async def collect_with_timeout() -> object:
                async with await AsyncConnection.connect(DATABASE_URL) as connection:
                    async with httpx.AsyncClient(
                        transport=httpx.MockTransport(slow_timeout)
                    ) as client:
                        service = NewsCollectionService(
                            providers=[
                                SecRssNewsProvider(user_agent="issue81-fixture/1", client=client)
                            ],
                            store=NewsRepository(connection),
                        )
                        return await service.collect_once()

            provider_task = asyncio.create_task(collect_with_timeout())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5)
                assert not provider_task.done()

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
                async with httpx.AsyncClient(
                    base_url=os.environ["API_BASE_URL"], timeout=15
                ) as client:
                    for symbol, timeframe, start, end in (
                        (
                            "BTCUSDT",
                            "1m",
                            experiment_candles[0].open_time,
                            experiment_candles[-1].open_time,
                        ),
                        *candle_ranges,
                    ):
                        chart = await client.get(
                            "/api/candles",
                            params={
                                "symbol": symbol,
                                "timeframe": timeframe,
                                "start": start.isoformat(),
                                "end": end.isoformat(),
                            },
                        )
                        assert chart.status_code == 200, chart.text
                        assert len(chart.json()) == 5
                    backtest = await client.post("/api/experiments", json=backtest_body)
                    assert backtest.status_code == 200, backtest.text
                    assert backtest.json()["metrics"]["trade_count"] > 0

                    definitions = []
                    for kind, parameters in (
                        ("moving_average", {"fast_window": 1, "slow_window": 2}),
                        ("rsi", {"period": 2}),
                    ):
                        created = await client.post(
                            "/api/strategy-definitions",
                            json={
                                "strategy_type": kind,
                                "name": f"issue81 technical {uuid4()}",
                                "parameters": parameters,
                            },
                        )
                        assert created.status_code == 201, created.text
                        body = created.json()
                        definitions.append(
                            {
                                "strategy_id": body["strategy_id"],
                                "version": body["version"],
                            }
                        )
                    search = await client.post(
                        "/api/search-runs",
                        json={
                            "strategy_versions": definitions,
                            **market,
                            "seed": 17,
                            "initial_equity": 1000,
                            "fees_bps": 0,
                            "slippage_bps": 0,
                            "max_candidates": 2,
                        },
                    )
                    assert search.status_code == 202, search.text
                    run_id = UUID(search.json()["id"])
                    read = await client.get(f"/api/search-runs/{run_id}")
                    assert read.status_code == 200, read.text
                    assert read.json()["state"] in ("queued", "running")

                    metrics = await client.get("/metrics")
                    assert metrics.status_code == 200, metrics.text
                    assert "# HELP csl_classification_jobs" in metrics.text
                    assert 'csl_classification_jobs{state="running"} 1' in metrics.text
                    assert "csl_classification_unclassified_articles" in metrics.text
            finally:
                release.set()
                collected = await asyncio.wait_for(provider_task, timeout=10)
            assert len(collected) == 1
            assert collected[0].failure_category == "provider_timeout"
            assert collected[0].error is not None

            async with await AsyncConnection.connect(DATABASE_URL) as connection:
                queue = PostgresClassificationJobQueue(connection)
                backlog = await queue.backlog(
                    model_version=model_version,
                    score_mapping_version=MAPPING,
                    now=datetime.now(UTC),
                )
                assert backlog.jobs["running"] == 1
                assert backlog.unclassified >= 3

            await admin.execute(
                """
                UPDATE classification_jobs
                SET lease_expires_at = now() - interval '1 second'
                WHERE model_version = %s AND state = 'running'
                """,
                (model_version,),
            )
            healthy = await asyncio.create_subprocess_exec(
                sys.executable,
                script,
                model_version,
                "healthy",
                env=model_environment,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            processes.append(healthy)

            async def all_classified() -> bool:
                cursor = await admin.execute(
                    """
                    SELECT count(*) FROM sentiment_results AS sr
                    JOIN news_items AS ni ON ni.id = sr.news_id
                    WHERE ni.url LIKE %s AND sr.model_version = %s
                    """,
                    (f"{prefix}%", model_version),
                )
                result_count = (await cursor.fetchone())[0]
                cursor = await admin.execute(
                    """
                    SELECT state, count(*) FROM classification_jobs
                    WHERE model_version = %s GROUP BY state
                    """,
                    (model_version,),
                )
                states = dict(await cursor.fetchall())
                return result_count == 3 and states == {"succeeded": 3}

            await _wait_until(
                all_classified,
                timeout=20,
                message="reclaimed model worker did not finish pending classifications",
            )
            await _terminate(healthy)
            assert healthy.returncode is not None

            async with await AsyncConnection.connect(DATABASE_URL) as connection:
                cursor = await connection.execute(
                    """
                    SELECT sr.label, sr.confidence, sr.score, sr.model_version,
                           sr.score_mapping_version
                    FROM sentiment_results AS sr
                    JOIN news_items AS ni ON ni.id = sr.news_id
                    WHERE ni.url LIKE %s
                    ORDER BY ni.url
                    """,
                    (f"{prefix}%",),
                )
                rows = await cursor.fetchall()
                assert rows == [
                    ("POSITIVE", 0.9, pytest.approx(0.85), model_version, MAPPING) for _ in range(3)
                ]
                cursor = await connection.execute(
                    """
                    SELECT count(*) FROM (
                        SELECT 1 FROM sentiment_results
                        WHERE model_version = %s
                        GROUP BY news_id, model_version, score_mapping_version
                        HAVING count(*) > 1
                    ) duplicates
                    """,
                    (model_version,),
                )
                assert await cursor.fetchone() == (0,)
            cursor = await admin.execute(
                """
                SELECT attempts, lease_generation, state
                FROM classification_jobs
                WHERE model_version = %s
                ORDER BY created_at, id
                LIMIT 1
                """,
                (model_version,),
            )
            attempts, generation, state = await cursor.fetchone()
            assert attempts >= 2
            assert generation >= 2
            assert state == "succeeded"
            async with await AsyncConnection.connect(DATABASE_URL) as connection:
                backlog = await PostgresClassificationJobQueue(connection).backlog(
                    model_version=model_version,
                    score_mapping_version=MAPPING,
                    now=datetime.now(UTC),
                )
                assert backlog.jobs == {
                    "queued": 0,
                    "running": 0,
                    "succeeded": 3,
                    "failed": 0,
                }
                assert backlog.unclassified == 0
    finally:
        for process in processes:
            await _terminate(process)
        await _admin_cleanup(
            prefix=prefix,
            model_version=model_version,
            run_id=run_id,
            candle_ranges=candle_ranges,
        )


async def _marker_and_running(marker: Path, admin: AsyncConnection, model_version: str) -> bool:
    if not marker.exists():
        return False
    cursor = await admin.execute(
        """
        SELECT 1 FROM classification_jobs
        WHERE model_version = %s AND state = 'running'
        LIMIT 1
        """,
        (model_version,),
    )
    return await cursor.fetchone() is not None


@pytest.mark.asyncio
async def test_rollback_to_old_role_keeps_results_and_reclaim_does_not_double_classify() -> None:
    model_version = FINBERT_MODEL_VERSION
    prefix = f"https://example.invalid/issue81/rollback/{uuid4()}"
    items = [_item(prefix, index, published=T + timedelta(minutes=index)) for index in range(2)]
    try:
        async with await AsyncConnection.connect(DATABASE_URL) as connection:
            assert await NewsRepository(connection).save_items(items) == 2
            await connection.commit()
            queue = PostgresClassificationJobQueue(connection)
            analyzer = FixedSentimentAnalyzer(
                model_version=model_version,
                default=SentimentProbabilities(positive=0.8, neutral=0.1, negative=0.1),
            )
            worker = ModelClassificationWorker(
                queue=queue,
                analyzer=analyzer,
                worker_id="worker-new",
                batch_limit=5,
            )
            first = await worker.run_cycle(now=T)
            assert (first.attempted, first.classified) == (2, 2)
            cursor = await connection.execute(
                """
                SELECT sr.news_id, sr.label, sr.confidence, sr.score, sr.created_at
                FROM sentiment_results AS sr
                JOIN news_items AS ni ON ni.id = sr.news_id
                WHERE ni.url LIKE %s
                ORDER BY ni.url
                """,
                (f"{prefix}%",),
            )
            baseline = await cursor.fetchall()
            assert len(baseline) == 2
            await connection.commit()

            sentiment_store = SentimentRepository(connection)
            pending = await sentiment_store.list_unclassified_items(
                model_version=model_version,
                score_mapping_version=MAPPING,
                limit=10,
            )
            pending_ids = {entry.id for entry in pending}
            assert all(item.id not in pending_ids for item in items)
            duplicate = SentimentClassification(
                news_id=items[0].id,
                label="NEGATIVE",
                confidence=0.99,
                score=-0.99,
                model_version=model_version,
                score_mapping_version=MAPPING,
                created_at=T + timedelta(minutes=5),
            )
            assert await sentiment_store.save_classification(duplicate) is False
            await connection.commit()

            restarted = await worker.run_cycle(now=T + timedelta(minutes=6))
            assert (restarted.attempted, restarted.classified) == (0, 0)
            assert restarted.backlog.jobs == {
                "queued": 0,
                "running": 0,
                "succeeded": 2,
                "failed": 0,
            }
            assert restarted.backlog.unclassified == 0
            cursor = await connection.execute(
                """
                SELECT sr.news_id, sr.label, sr.confidence, sr.score, sr.created_at
                FROM sentiment_results AS sr
                JOIN news_items AS ni ON ni.id = sr.news_id
                WHERE ni.url LIKE %s
                ORDER BY ni.url
                """,
                (f"{prefix}%",),
            )
            assert await cursor.fetchall() == baseline
    finally:
        await _admin_cleanup(prefix=prefix, model_version=model_version)
