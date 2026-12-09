from __future__ import annotations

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


async def seed_context() -> tuple[datetime, datetime, UUID, UUID]:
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
        baseline = Metrics(0.1, 10, 0.5, 0.1, 3, 2.0, 1.0)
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
        repository = LeaderboardRepository(connection)
        await repository.refresh_context("BTCUSDT", "1m", start, end)
    return start, end, first, second


@pytest.mark.asyncio
async def test_leaderboard_materializes_context_ranks_and_recomputes_score() -> None:
    start, end, first, second = await seed_context()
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
            formula=LeaderboardScore(return_weight=1, win_weight=0, risk_weight=0),
        )
        assert changed[0].score == pytest.approx(60)
        await repository.refresh_context(
            "BTCUSDT",
            "1m",
            start,
            end,
            formula=LeaderboardScore(return_weight=1, win_weight=0, risk_weight=0),
        )
        stored = await connection.execute(
            "SELECT score FROM leaderboard_entries WHERE experiment_id = %s", (second,)
        )
        assert (await stored.fetchone())[0] == pytest.approx(60)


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
