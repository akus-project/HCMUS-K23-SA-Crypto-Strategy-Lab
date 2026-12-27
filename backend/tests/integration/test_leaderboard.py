from __future__ import annotations

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from psycopg import AsyncConnection

from lab.api import app
from lab.backtest.engine import Simulation
from lab.backtest.evaluation import Metrics
from lab.backtest.experiments import ExperimentInput, ExperimentRepository
from lab.leaderboard.persistence import LeaderboardRepository
from lab.leaderboard.ranking import LeaderboardScore
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository


async def seed_context(*, refresh: bool = True) -> tuple[datetime, datetime, UUID, UUID]:
    minute_offset = uuid4().int % (365 * 24 * 60)
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(minutes=minute_offset)
    end = start + timedelta(days=1)
    strategy_id = uuid4()
    registry = create_default_registry()
    simulation = Simulation((), (1000.0, 1000.0), 1000.0)
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        "hash-1",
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
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection).add(
            StrategyDefinition(
                strategy_id,
                1,
                "rsi",
                f"Leaderboard {uuid4()}",
                "momentum",
                {"period": 2},
                registry.parameter_schema("rsi"),
            )
        )
        experiments = ExperimentRepository(connection)
        baseline = Metrics(0.1, 10, 0.8, 0.1, 3, 2.0, 1.0)
        better = Metrics(0.2, 20, 0.6, 0.05, 4, 3.0, 1.2)
        null = Metrics(0.0, 0, 0, 0, 0, None, None)
        first = await experiments.add(inputs, simulation, baseline)
        second = await experiments.add(inputs, simulation, better)
        await experiments.add(inputs, simulation, null)
        await connection.execute(
            """
            INSERT INTO experiments (
                id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                strategy_definition_id, strategy_version, combination, fees_bps,
                slippage_bps, seed, engine_version, code_revision, status, metrics, completed_at
            )
            SELECT %s, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                   strategy_definition_id, strategy_version, combination, fees_bps,
                   slippage_bps, seed, engine_version, code_revision, 'failed', metrics,
                   completed_at
            FROM experiments WHERE id = %s
            """,
            (uuid4(), first),
        )
        if refresh:
            await LeaderboardRepository(connection).refresh_context("BTCUSDT", "1m", start, end)
    return start, end, first, second


@pytest.mark.asyncio
async def test_leaderboard_materializes_context_ranks_and_recomputes_score() -> None:
    start, end, first, second = await seed_context()
    new_formula = LeaderboardScore(return_weight=0, win_weight=1, risk_weight=0)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = LeaderboardRepository(connection)
        entries = await repository.entries("BTCUSDT", "1m", start, end)
        assert [entry.experiment_id for entry in entries] == [second, first]
        other = await repository.entries("ETHUSDT", "1m", start, end)
        assert other == []
        changed = await repository.entries(
            "BTCUSDT",
            "1m",
            start,
            end,
            formula=new_formula,
        )
        assert changed[0].experiment_id == first
        assert changed[0].score == pytest.approx(80)
        await repository.refresh_context(
            "BTCUSDT",
            "1m",
            start,
            end,
            formula=new_formula,
        )
        stored = await connection.execute(
            "SELECT score FROM leaderboard_entries WHERE experiment_id = %s", (first,)
        )
        assert (await stored.fetchone())[0] == pytest.approx(80)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
    assert response.status_code == 200
    assert [row["experiment_id"] for row in response.json()] == [str(first), str(second)]
    assert [row["score"] for row in response.json()] == pytest.approx([80, 60])

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        experiments = ExperimentRepository(connection)
        inputs, _, _ = await experiments.get(first)
        golden = Metrics(0.2, 20, 0.6, 0.1, 3, 2, 1)
        golden_id = await experiments.add(
            inputs,
            Simulation((), (1000.0, 1000.0), 1000.0),
            golden,
        )
        repository = LeaderboardRepository(connection)
        await repository.refresh_context("BTCUSDT", "1m", start, end)

        stored_input, stored_metrics, stored_trades = await experiments.get(golden_id)
        stored_score = await connection.execute(
            "SELECT score FROM leaderboard_entries WHERE experiment_id = %s", (golden_id,)
        )
        stored_score_row = await stored_score.fetchone()
        entries = await repository.entries("BTCUSDT", "1m", start, end)

    assert stored_input == inputs
    assert stored_metrics == golden
    assert stored_trades == ()
    assert stored_score_row is not None
    assert stored_score_row[0] == pytest.approx(66)
    assert [entry.experiment_id for entry in entries] == [second, first, golden_id]


@pytest.mark.asyncio
async def test_concurrent_refreshes_publish_one_ranking_for_a_new_context() -> None:
    start, end, first, second = await seed_context(refresh=False)
    context = ("BTCUSDT", "1m", start, end)
    database_url = os.environ["DATABASE_URL"]
    async with (
        await AsyncConnection.connect(database_url) as writer,
        await AsyncConnection.connect(database_url) as concurrent_writer,
    ):
        repository = LeaderboardRepository(writer)
        async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
            async with writer.transaction():
                await repository.refresh_context(*context)
                tasks.create_task(
                    LeaderboardRepository(concurrent_writer).refresh_context(*context)
                )
                while True:
                    blockers = await writer.execute(
                        "SELECT pg_blocking_pids(%s)", (concurrent_writer.info.backend_pid,)
                    )
                    if writer.info.backend_pid in (await blockers.fetchone())[0]:
                        break
        assert [row.experiment_id for row in await repository.entries(*context)] == [second, first]


@pytest.mark.asyncio
async def test_leaderboard_api_sorts_and_returns_traceability() -> None:
    start, end, _, _ = await seed_context()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "sort_by": "total_return",
                "limit": 1,
            },
        )
        invalid = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "XRPUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
    assert response.status_code == 200
    assert len(response.json()) == 1
    row = response.json()[0]
    assert {
        "experiment_id",
        "strategy_definition_id",
        "strategy_version",
        "parameters",
        "dataset_hash",
        "score",
        "metrics",
    } <= row.keys()
    assert invalid.status_code == 400


@pytest.mark.asyncio
async def test_leaderboard_api_default_top_k_drawdown_sort_and_null_exclusion() -> None:
    minute_offset = uuid4().int % (365 * 24 * 60)
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(minutes=minute_offset)
    end = start + timedelta(days=2)
    strategy_id = uuid4()
    registry = create_default_registry()
    simulation = Simulation((), (1000.0, 1000.0), 1000.0)
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        "hash-top-k",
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
    expected_ranked: list[UUID] = []
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection).add(
            StrategyDefinition(
                strategy_id,
                1,
                "rsi",
                f"TopK {uuid4()}",
                "momentum",
                {"period": 2},
                registry.parameter_schema("rsi"),
            )
        )
        experiments = ExperimentRepository(connection)
        for index in range(12):
            metrics = Metrics(
                total_return=0.05 + index * 0.01,
                net_pnl=10.0 + index,
                win_rate=0.5,
                max_drawdown=0.30 - index * 0.02,
                trade_count=3,
                profit_factor=2.0,
                sharpe_ratio=1.0 + index * 0.1,
            )
            expected_ranked.append(await experiments.add(inputs, simulation, metrics))
        null_sharpe_id = await experiments.add(
            inputs, simulation, Metrics(0.9, 90, 0.9, 0.001, 5, 4.0, None)
        )
        zero_trade_id = await experiments.add(
            inputs, simulation, Metrics(0.0, 0.0, 0.0, 0.0, 0, None, None)
        )
        await LeaderboardRepository(connection).refresh_context("BTCUSDT", "1m", start, end)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        default_view = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
        drawdown_asc = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "sort_by": "max_drawdown",
                "limit": 20,
            },
        )
        drawdown_desc = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "sort_by": "max_drawdown",
                "descending": True,
                "limit": 20,
            },
        )
    assert default_view.status_code == 200
    default_rows = default_view.json()
    assert len(default_rows) == 10
    assert [UUID(row["experiment_id"]) for row in default_rows] == list(reversed(expected_ranked))[
        :10
    ]
    assert drawdown_asc.status_code == 200
    asc_ids = [UUID(row["experiment_id"]) for row in drawdown_asc.json()]
    assert asc_ids == list(reversed(expected_ranked))
    assert null_sharpe_id not in asc_ids
    assert zero_trade_id not in asc_ids
    assert drawdown_desc.status_code == 200
    desc_ids = [UUID(row["experiment_id"]) for row in drawdown_desc.json()]
    assert desc_ids == expected_ranked
    assert null_sharpe_id not in desc_ids
    assert zero_trade_id not in desc_ids


@pytest.mark.asyncio
async def test_committed_leaderboard_refresh_notifies_other_processes() -> None:
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as listener:
        await listener.execute("LISTEN leaderboard_updated")
        start, end, _, _ = await seed_context()
        async with asyncio.timeout(3):
            events = listener.notifies(stop_after=1)
            try:
                notification = await anext(events)
            finally:
                await events.aclose()
        assert json.loads(notification.payload) == {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "start": start.isoformat(),
            "end": end.isoformat(),
        }
