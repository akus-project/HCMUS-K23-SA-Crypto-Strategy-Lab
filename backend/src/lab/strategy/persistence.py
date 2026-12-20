"""Async psycopg adapter for immutable strategy definition versions."""

from __future__ import annotations

from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Json

from lab.strategy.definitions import StrategyDefinition, thaw


class StrategyDefinitionRepository:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, definition: StrategyDefinition) -> None:
        await self._connection.execute(
            "INSERT INTO strategy_definitions "
            "(strategy_id, version, strategy_type, name, category, params_schema, parameters) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                definition.strategy_id,
                definition.version,
                definition.strategy_type,
                definition.name,
                definition.category,
                Json(thaw(definition.params_schema)),
                Json(thaw(definition.parameters)),
            ),
        )

    async def get(self, strategy_id: UUID, version: int) -> StrategyDefinition:
        cursor = await self._connection.execute(
            "SELECT strategy_id, version, strategy_type, name, category, parameters, params_schema "
            "FROM strategy_definitions WHERE strategy_id = %s AND version = %s",
            (strategy_id, version),
        )
        row = await cursor.fetchone()
        if row is None:
            raise ValueError(f"strategy definition {strategy_id} version {version} not found")
        return StrategyDefinition(
            strategy_id=row[0],
            version=row[1],
            strategy_type=row[2],
            name=row[3],
            category=row[4],
            parameters=row[5],
            params_schema=row[6],
        )

    async def list_all(self, *, limit: int = 200) -> list[StrategyDefinition]:
        cursor = await self._connection.execute(
            "SELECT strategy_id, version, strategy_type, name, category, parameters, params_schema "
            "FROM strategy_definitions "
            "ORDER BY name ASC, version DESC, strategy_id ASC "
            "LIMIT %s",
            (limit,),
        )
        rows = await cursor.fetchall()
        return [
            StrategyDefinition(
                strategy_id=row[0],
                version=row[1],
                strategy_type=row[2],
                name=row[3],
                category=row[4],
                parameters=row[5],
                params_schema=row[6],
            )
            for row in rows
        ]

    async def next_version(self, strategy_id: UUID) -> int:
        cursor = await self._connection.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM strategy_definitions WHERE strategy_id = %s",
            (strategy_id,),
        )
        row = await cursor.fetchone()
        return int(row[0]) if row is not None else 1
