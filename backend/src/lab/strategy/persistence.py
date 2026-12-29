"""Async psycopg adapter for immutable strategy definition versions."""

from __future__ import annotations

from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Json

from lab.strategy.definitions import StrategyDefinition, thaw


class StrategyDefinitionRepository:
    def __init__(self, connection: AsyncConnection, *, owner_id: str = "legacy:quarantine") -> None:
        self._connection = connection
        self._owner_id = owner_id

    async def add(self, definition: StrategyDefinition, *, owner_id: str | None = None) -> None:
        await self._connection.execute(
            "INSERT INTO strategy_definitions "
            "(strategy_id, version, strategy_type, name, category, "
            "params_schema, parameters, owner_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                definition.strategy_id,
                definition.version,
                definition.strategy_type,
                definition.name,
                definition.category,
                Json(thaw(definition.params_schema)),
                Json(thaw(definition.parameters)),
                owner_id or self._owner_id,
            ),
        )

    async def get(self, strategy_id: UUID, version: int) -> StrategyDefinition:
        cursor = await self._connection.execute(
            "SELECT strategy_id, version, strategy_type, name, category, parameters, params_schema "
            "FROM strategy_definitions WHERE strategy_id = %s AND version = %s AND owner_id = %s",
            (strategy_id, version, self._owner_id),
        )
        row = await cursor.fetchone()
        if row is None:
            raise ValueError("strategy definition not found")
        return StrategyDefinition(
            strategy_id=row[0],
            version=row[1],
            strategy_type=row[2],
            name=row[3],
            category=row[4],
            parameters=row[5],
            params_schema=row[6],
        )

    async def list_all(self, *, owner_id: str, limit: int = 200) -> list[StrategyDefinition]:
        cursor = await self._connection.execute(
            "SELECT strategy_id, version, strategy_type, name, category, parameters, params_schema "
            "FROM strategy_definitions WHERE owner_id = %s "
            "OR (%s = 'demo:local-only' AND owner_id = 'legacy:quarantine') "
            "ORDER BY name ASC, version DESC, strategy_id ASC "
            "LIMIT %s",
            (owner_id, owner_id, limit),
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

    async def next_version(self, strategy_id: UUID, *, owner_id: str) -> int:
        cursor = await self._connection.execute(
            "SELECT MAX(version) FROM strategy_definitions "
            "WHERE strategy_id = %s AND owner_id = %s",
            (strategy_id, owner_id),
        )
        row = await cursor.fetchone()
        if row is None or row[0] is None:
            raise KeyError("strategy definition not found")
        return int(row[0]) + 1
