from __future__ import annotations

import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection

from conftest import SYNTHETIC_OWNER
from lab.api import app
from lab.backtest.engine import simulate
from lab.backtest.evaluation import evaluate
from lab.backtest.experiments import ExperimentInput, ExperimentRepository, dataset_hash
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.domain import Signal, StrategyContext
from lab.strategy.persistence import StrategyDefinitionRepository


def candles() -> list[Candle]:
    return [
        Candle(
            "BTCUSDT",
            "1m",
            datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=i),
            Decimal(str(value)),
            Decimal(str(value + 1)),
            Decimal(str(value - 1)),
            Decimal(str(value)),
            Decimal("2"),
            True,
        )
        for i, value in enumerate((100, 110, 120, 90, 80))
    ]


class SequenceStrategy:
    def __init__(self, signals: tuple[Signal, ...]) -> None:
        self.signals = signals

    def analyze(self, context: StrategyContext) -> Signal:
        return self.signals[len(context.candles) - 1]


@pytest.mark.asyncio
async def test_experiments_are_distinct_and_trades_are_atomic() -> None:
    history = candles()
    strategy_id = uuid4()
    identity = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=history[0].open_time,
        dataset_end=history[-1].open_time,
        dataset_hash=dataset_hash(history),
        strategy_definition_id=strategy_id,
        strategy_version=1,
        parameters={"period": 2},
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        seed=7,
        engine_version="1",
        code_revision="fixture-revision",
    )
    result = simulate(
        history,
        SequenceStrategy((Signal.BUY, Signal.HOLD, Signal.HOLD, Signal.HOLD, Signal.HOLD)),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
    )
    metrics = evaluate(result, timeframe="1m")
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection).add(
            StrategyDefinition(
                strategy_id,
                1,
                "rsi",
                f"RSI {strategy_id}",
                "momentum",
                {"period": 2},
                create_default_registry().parameter_schema("rsi"),
            )
        )
        repository = ExperimentRepository(connection)
        first = await repository.add(identity, result, metrics)
        second = await repository.add(identity, result, metrics)
        assert first != second
        stored_input, stored_metrics, stored_trades = await repository.get(first)
        assert stored_input == identity
        assert stored_metrics.trade_count == 1
        assert len(stored_trades) == 1
        assert stored_trades[0].pnl == pytest.approx(result.trades[0].pnl)
        changed = replace(identity, dataset_hash="changed")
        third = await repository.add(changed, result, metrics)
        assert (await repository.get(third))[0].dataset_hash == "changed"


@pytest.mark.asyncio
async def test_experiment_api_replays_persisted_strategy_and_candles() -> None:
    history = candles()
    strategy_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection, owner_id=SYNTHETIC_OWNER).add(
            StrategyDefinition(
                strategy_id,
                1,
                "moving_average",
                f"MA {strategy_id}",
                "trend",
                {"fast_window": 1, "slow_window": 2},
                create_default_registry().parameter_schema("moving_average"),
            )
        )
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        for candle in history:
            repository.upsert(candle)
    payload = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": history[0].open_time.isoformat(),
        "end": history[-1].open_time.isoformat(),
        "strategy_definition_id": str(strategy_id),
        "strategy_version": 1,
        "initial_equity": 1000,
        "fees_bps": 2,
        "slippage_bps": 1,
        "seed": 13,
    }
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        source = await connection.execute(
            """
            SELECT source_revision FROM context_revisions
            WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
            """,
            ("BTCUSDT", "1m", history[0].open_time, history[-1].open_time),
        )
        previous = await source.fetchone()
        before = previous[0] if previous else 0
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        first = await client.post("/api/experiments", json=payload)
        second = await client.post("/api/experiments", json=payload)
        assert first.status_code == 200, first.text
        assert second.status_code == 200, second.text
        assert first.json()["id"] != second.json()["id"]
        assert first.json()["metrics"] == second.json()["metrics"]
        detailed = await client.get(f"/api/experiments/{first.json()['id']}")
        trades = await client.get(f"/api/experiments/{first.json()['id']}/trades")
        missing = await client.post(
            "/api/experiments",
            json={**payload, "end": (history[-1].open_time + timedelta(minutes=1)).isoformat()},
        )
    assert detailed.status_code == 200
    assert detailed.json()["inputs"]["dataset_hash"] == dataset_hash(history)
    assert detailed.json()["inputs"]["strategy_version"] == 1
    assert detailed.json()["inputs"]["code_revision"]
    assert trades.status_code == 200
    assert len(trades.json()) > 0
    assert missing.status_code == 400
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        revision = await connection.execute(
            """
            SELECT source_revision FROM context_revisions
            WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
            """,
            ("BTCUSDT", "1m", history[0].open_time, history[-1].open_time),
        )
        assert (await revision.fetchone())[0] == before + 2
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM experiments WHERE strategy_definition_id = %s",
                (strategy_id,),
            ).fetchone()[0]
            == 2
        )
        CandleRepository(connection).upsert(replace(history[2], close=Decimal("119")))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        changed = await client.post("/api/experiments", json=payload)
    assert changed.status_code == 200
    assert changed.json()["dataset_hash"] != first.json()["dataset_hash"]
