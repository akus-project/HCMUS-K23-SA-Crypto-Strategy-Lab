from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from psycopg import AsyncConnection
from redis.asyncio import Redis

from lab.api import app
from lab.backtest.engine import Simulation
from lab.backtest.evaluation import Metrics
from lab.backtest.experiments import ExperimentInput, ExperimentRepository
from lab.config import redis_url
from lab.leaderboard.persistence import LeaderboardRepository
from lab.leaderboard.streams import (
    PROJECTOR_GROUP,
    RESULT_STREAM_KEY,
    OutboxRelay,
    StreamsProjector,
    switch_context_writer,
)
from lab.search.queue import PostgresJobQueue
from lab.search.result_events import ResultEventRepository, advance_context
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository

pytestmark = pytest.mark.no_auto_auth


async def _seed_owner_run(
    conn: AsyncConnection,
    owner_id: str,
    start: datetime,
    end: datetime,
    metrics: Metrics,
):
    strategy_id = uuid4()
    run_id = uuid4()
    registry = create_default_registry()
    await StrategyDefinitionRepository(conn).add(
        StrategyDefinition(
            strategy_id,
            1,
            "rsi",
            f"Streams {uuid4()}",
            "momentum",
            {"period": 2},
            registry.parameter_schema("rsi"),
        ),
        owner_id=owner_id,
    )
    await PostgresJobQueue(conn).create_run(
        run_id=run_id,
        seed=1,
        inputs={},
        limits={"max_candidates": 2},
        owner_id=owner_id,
    )
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        "hash-streams",
        strategy_id,
        1,
        {"period": 2},
        1000,
        0,
        0,
        1,
        "1",
        "revision",
    )
    exp_id = await ExperimentRepository(conn).add(
        inputs, Simulation((), (1000.0, 1000.0), 1000.0), metrics, owner_id=owner_id
    )
    return run_id, exp_id


@pytest.mark.asyncio
async def test_relay_after_xadd_crash_and_reclaim_between_replicas() -> None:
    url = redis_url()
    assert url is not None
    redis = Redis.from_url(url, decode_responses=True)
    owner = f"oidc:streams-{uuid4()}"
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(
        minutes=uuid4().int % 10000
    )
    end = start + timedelta(days=1)
    context = ("BTCUSDT", "1m", start, end)

    try:
        await redis.delete(RESULT_STREAM_KEY)
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as conn:
            run_id, exp_1 = await _seed_owner_run(
                conn, owner, start, end, Metrics(0.1, 10, 0.8, 0.1, 3, 2.0, 1.0)
            )
            async with conn.transaction():
                await ResultEventRepository(conn).commit(run_id, 0, exp_1, context)

            relay = OutboxRelay(conn, redis)
            with pytest.raises(RuntimeError, match="simulated relay crash after XADD"):
                await relay.relay_once("relay-1", fail_after_xadd=True)

            # Outbox row remains unpublished; once lease expires, retry republishes cleanly
            after_lease = datetime.now(UTC) + timedelta(seconds=31)
            assert await relay.relay_once("relay-2", now=after_lease) >= 1
            assert await relay.relay_once("relay-2", now=after_lease) == 0

            # Replica 1 reads without ACKing (simulating crash before commit), Replica 2 reclaims
            projector = StreamsProjector(conn, redis)
            await projector.ensure_group()
            pending = await redis.xreadgroup(
                PROJECTOR_GROUP, "replica-1", {RESULT_STREAM_KEY: ">"}, count=10
            )
            assert len(pending) == 1

            reclaimed = await projector.consume_once("replica-2", count=10, min_idle_ms=0)
            assert reclaimed >= 1

            row = await (
                await conn.execute(
                    "SELECT source_revision, projected_revision FROM context_revisions "
                    "WHERE owner_id = %s AND symbol = %s AND timeframe = %s "
                    "AND dataset_start = %s AND dataset_end = %s",
                    (owner, *context),
                )
            ).fetchone()
            assert row == (1, 1)
    finally:
        await redis.aclose()


@pytest.mark.asyncio
async def test_poison_quarantine_redrive_and_redis_loss_reconciliation() -> None:
    url = redis_url()
    assert url is not None
    redis = Redis.from_url(url, decode_responses=True)
    poison_owner = f"oidc:poison-{uuid4()}"
    healthy_owner = f"oidc:healthy-{uuid4()}"
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(
        minutes=uuid4().int % 10000
    )
    end = start + timedelta(days=1)
    context = ("BTCUSDT", "1m", start, end)

    try:
        await redis.delete(RESULT_STREAM_KEY)
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as conn:
            p_run, p_exp = await _seed_owner_run(
                conn, poison_owner, start, end, Metrics(0.1, 10, 0.8, 0.1, 3, 2.0, 1.0)
            )
            h_run, h_exp = await _seed_owner_run(
                conn, healthy_owner, start, end, Metrics(0.3, 30, 0.9, 0.05, 5, 3.0, 1.5)
            )
            poison_event_id = uuid4()
            p_rev = await advance_context(conn, context, owner_id=poison_owner)
            await conn.execute(
                """
                INSERT INTO result_outbox (
                    event_id, event_type, schema_version, run_id, candidate_index,
                    experiment_id, symbol, timeframe, dataset_start, dataset_end,
                    source_revision, occurred_at, owner_id
                ) VALUES (%s, 'UnknownEvent', 99, %s, 0, %s, %s, %s, %s, %s, %s, now(), %s)
                """,
                (poison_event_id, p_run, p_exp, *context, p_rev, poison_owner),
            )
            async with conn.transaction():
                await ResultEventRepository(conn).commit(h_run, 0, h_exp, context)

            relay = OutboxRelay(conn, redis)
            await relay.relay_once("relay-1")

            projector = StreamsProjector(conn, redis)
            await projector.consume_once("replica-1", count=10, min_idle_ms=0)

            quarantined = await (
                await conn.execute(
                    "SELECT reason, redriven_at FROM result_outbox_quarantine WHERE event_id = %s",
                    (poison_event_id,),
                )
            ).fetchone()
            assert quarantined == ("unsupported_result_event", None)

            # Healthy owner still projected despite poison event in stream
            h_rev = await (
                await conn.execute(
                    "SELECT source_revision, projected_revision FROM context_revisions "
                    "WHERE owner_id = %s AND symbol = %s AND timeframe = %s "
                    "AND dataset_start = %s AND dataset_end = %s",
                    (healthy_owner, *context),
                )
            ).fetchone()
            assert h_rev == (1, 1)

            # Redrive resets published_at and marks redriven_at
            assert await projector.redrive_quarantined(poison_event_id) is True

            # Simulate Redis loss/flush: PostgreSQL reconciliation recovers new commits
            h_run_2, h_exp_2 = await _seed_owner_run(
                conn, healthy_owner, start, end, Metrics(0.4, 40, 0.9, 0.04, 6, 3.5, 1.8)
            )
            async with conn.transaction():
                await ResultEventRepository(conn).commit(h_run_2, 0, h_exp_2, context)
            await redis.flushdb()
            assert await projector.reconcile_once() >= 1
            h_rev_after = await (
                await conn.execute(
                    "SELECT source_revision, projected_revision FROM context_revisions "
                    "WHERE owner_id = %s AND symbol = %s AND timeframe = %s "
                    "AND dataset_start = %s AND dataset_end = %s",
                    (healthy_owner, *context),
                )
            ).fetchone()
            assert h_rev_after == (2, 2)
    finally:
        await redis.aclose()


@pytest.mark.asyncio
async def test_single_writer_cutover_and_stale_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.setattr(app.state, "trusted_demo_launcher", True, raising=False)
    url = redis_url()
    assert url is not None
    redis = Redis.from_url(url, decode_responses=True)
    owner = "demo:local-only"
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(
        minutes=uuid4().int % 10000
    )
    end = start + timedelta(days=1)
    context = ("BTCUSDT", "1m", start, end)

    try:
        await redis.delete(RESULT_STREAM_KEY)
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as conn:
            run_1, exp_1 = await _seed_owner_run(
                conn, owner, start, end, Metrics(0.1, 10, 0.8, 0.1, 3, 2.0, 1.0)
            )
            async with conn.transaction():
                await ResultEventRepository(conn).commit(run_1, 0, exp_1, context)
            await LeaderboardRepository(conn).refresh_context(*context, owner_id=owner)

            projector = StreamsProjector(conn, redis)
            await projector.reconcile_once()
            await switch_context_writer(conn, owner, context, "projector")

            # Add second result: sync refresh_context is fenced off, so rank stays stale until
            # projector consumes/reconciles
            run_2, exp_2 = await _seed_owner_run(
                conn, owner, start, end, Metrics(0.5, 50, 0.9, 0.02, 5, 4.0, 2.0)
            )
            async with conn.transaction():
                await ResultEventRepository(conn).commit(run_2, 0, exp_2, context)
            await LeaderboardRepository(conn).refresh_context(*context, owner_id=owner)

            transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as client:
                stale_resp = await client.get(
                    "/api/leaderboard",
                    params={
                        "symbol": "BTCUSDT",
                        "timeframe": "1m",
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                    },
                )
                assert stale_resp.status_code == 200
                assert stale_resp.headers["X-Leaderboard-Source-Revision"] == "2"
                assert stale_resp.headers["X-Leaderboard-Projected-Revision"] == "1"
                assert stale_resp.headers["X-Leaderboard-Stale"] == "true"

                # Committed experiment lookup remains available even while rank is stale
                exp_resp = await client.get(f"/api/experiments/{exp_2}")
                assert exp_resp.status_code == 200

            await OutboxRelay(conn, redis).relay_once("relay-1")
            await projector.consume_once("replica-1", count=10, min_idle_ms=0)

            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as client:
                fresh_resp = await client.get(
                    "/api/leaderboard",
                    params={
                        "symbol": "BTCUSDT",
                        "timeframe": "1m",
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                    },
                )
                assert fresh_resp.status_code == 200
                assert fresh_resp.headers["X-Leaderboard-Stale"] == "false"
                assert [row["experiment_id"] for row in fresh_resp.json()] == [
                    str(exp_2),
                    str(exp_1),
                ]

            # Rollback single-writer ownership to sync
            await switch_context_writer(conn, owner, context, "sync")
    finally:
        await redis.aclose()
