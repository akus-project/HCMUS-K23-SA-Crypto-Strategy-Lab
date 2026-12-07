from __future__ import annotations

import os
import uuid

import pytest
from psycopg import AsyncConnection
from psycopg.errors import CheckViolation, InsufficientPrivilege, UniqueViolation
from psycopg.types.json import Json

from lab.strategy import Signal, StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.resolution import StrategyDefinitionResolver


@pytest.mark.asyncio
async def test_strategy_definition_versions_are_persisted_immutably() -> None:
    connection = await AsyncConnection.connect(os.environ["DATABASE_URL"], connect_timeout=2)
    strategy_id = uuid.uuid4()
    registry = create_default_registry()
    schema = registry.parameter_schema("moving_average")
    first = StrategyDefinition(
        strategy_id,
        1,
        "moving_average",
        f"Moving Average {strategy_id}",
        "trend",
        {"fast_window": 5, "slow_window": 10},
        schema,
    )
    second = first.revise({"fast_window": 8, "slow_window": 12})
    try:
        repository = StrategyDefinitionRepository(connection)
        await repository.add(first)
        await repository.add(second)
        assert await repository.get(strategy_id, 1) == first
        assert await repository.get(strategy_id, 2) == second
        persisted_first = await repository.get(strategy_id, 1)
        assert (
            registry.create(persisted_first.strategy_type, persisted_first.parameters).analyze(
                _market_context()
            )
            is Signal.BUY
        )
        with pytest.raises(ValueError, match="not found"):
            await repository.get(strategy_id, 3)

        pinned_id, hold_id, composite_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        moving_schema = registry.parameter_schema("moving_average")
        pinned_v1 = StrategyDefinition(
            pinned_id,
            1,
            "moving_average",
            f"Pinned MA {pinned_id}",
            "trend",
            {"fast_window": 2, "slow_window": 3},
            moving_schema,
        )
        pinned_v2 = pinned_v1.revise({"fast_window": 1, "slow_window": 2})
        hold_v1 = StrategyDefinition(
            hold_id,
            1,
            "rsi",
            f"Hold RSI {hold_id}",
            "momentum",
            {"period": 14},
            registry.parameter_schema("rsi"),
        )
        composite = StrategyDefinition(
            composite_id,
            1,
            "composite",
            f"Composite {composite_id}",
            "composite",
            {
                "children": [
                    {"strategy_id": str(pinned_id), "version": 1},
                    {"strategy_id": str(hold_id), "version": 1},
                ],
                "policy": {"type": "weighted", "weights": [1.0, 0.0]},
            },
            {"type": "object"},
        )
        await repository.add(pinned_v1)
        await repository.add(pinned_v2)
        await repository.add(hold_v1)
        await repository.add(composite)
        resolver = StrategyDefinitionResolver(repository, registry)
        market = _market_context([1, 10, 9])
        assert (await resolver.resolve(composite_id, 1)).analyze(market) is Signal.BUY
        assert (await resolver.resolve(pinned_id, 2)).analyze(market) is Signal.SELL

        duplicate_name = StrategyDefinition(
            uuid.uuid4(),
            1,
            first.strategy_type,
            first.name,
            first.category,
            first.parameters,
            first.params_schema,
        )
        with pytest.raises(UniqueViolation):
            async with connection.transaction():
                await repository.add(duplicate_name)
        with pytest.raises(InsufficientPrivilege):
            async with connection.transaction():
                await connection.execute(
                    "UPDATE strategy_definitions SET name = 'changed' "
                    "WHERE strategy_id = %s AND version = 1",
                    (strategy_id,),
                )
        with pytest.raises(InsufficientPrivilege):
            async with connection.transaction():
                await connection.execute(
                    "DELETE FROM strategy_definitions WHERE strategy_id = %s", (strategy_id,)
                )
        with pytest.raises(InsufficientPrivilege):
            async with connection.transaction():
                await connection.execute("TRUNCATE strategy_definitions")
        with pytest.raises(InsufficientPrivilege):
            async with connection.transaction():
                await connection.execute("ALTER TABLE strategy_definitions DISABLE TRIGGER ALL")
        with pytest.raises(InsufficientPrivilege):
            async with connection.transaction():
                table_name = f"app_ddl_probe_{uuid.uuid4().hex}"
                await connection.execute(f"CREATE TABLE public.{table_name} (id int)")
        with pytest.raises(CheckViolation):
            async with connection.transaction():
                await connection.execute(
                    "INSERT INTO strategy_definitions "
                    "(strategy_id, version, strategy_type, name, category, "
                    "params_schema, parameters) "
                    "VALUES (%s, 1, 'rsi', %s, 'momentum', %s, %s)",
                    (uuid.uuid4(), f"Invalid JSON {uuid.uuid4()}", Json([]), Json({})),
                )
        with pytest.raises(CheckViolation):
            async with connection.transaction():
                await connection.execute(
                    "INSERT INTO strategy_definitions "
                    "(strategy_id, version, strategy_type, name, category, "
                    "params_schema, parameters) "
                    "VALUES (%s, 1, 'rsi', %s, 'momentum', %s, %s)",
                    (uuid.uuid4(), f"Invalid JSON {uuid.uuid4()}", Json({}), Json([])),
                )
    finally:
        await connection.rollback()
        await connection.close()


def _market_context(prices: list[float] | None = None):
    from lab.strategy.domain import StrategyContext

    values = prices or [float(i) for i in range(1, 14)]
    candles = tuple(
        type("Candle", (), {"high": value, "low": value, "close": value})() for value in values
    )
    return StrategyContext("BTCUSDT", "1m", candles)
