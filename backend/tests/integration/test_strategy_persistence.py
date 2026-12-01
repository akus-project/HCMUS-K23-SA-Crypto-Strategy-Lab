from __future__ import annotations

import os
import uuid

import pytest
from psycopg import AsyncConnection
from psycopg.errors import UniqueViolation

from lab.strategy import StrategyDefinition
from lab.strategy.persistence import StrategyDefinitionRepository


@pytest.mark.asyncio
async def test_strategy_definition_versions_are_persisted_immutably() -> None:
    connection = await AsyncConnection.connect(os.environ["DATABASE_URL"], connect_timeout=2)
    strategy_id = uuid.uuid4()
    first = StrategyDefinition(
        strategy_id, 1, "moving_average", "Moving Average", "trend", {"fast": 5}
    )
    second = first.revise({"fast": 8})
    try:
        async with connection.transaction():
            repository = StrategyDefinitionRepository(connection)
            await repository.add(first)
            await repository.add(second)
        async with connection.transaction():
            repository = StrategyDefinitionRepository(connection)
            assert await repository.get(strategy_id, 1) == first
            assert await repository.get(strategy_id, 2) == second
            with pytest.raises(ValueError, match="not found"):
                await repository.get(strategy_id, 3)
        with pytest.raises(UniqueViolation):
            async with connection.transaction():
                await StrategyDefinitionRepository(connection).add(first)
    finally:
        async with connection.transaction():
            await connection.execute(
                "DELETE FROM strategy_definitions WHERE strategy_id = %s", (strategy_id,)
            )
        await connection.close()
