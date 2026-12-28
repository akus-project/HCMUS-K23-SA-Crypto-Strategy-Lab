"""Durable, pointer-only accepted search results and context source revisions."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from psycopg import AsyncConnection

Context = tuple[str, str, datetime, datetime]


def require_supported_version(event_type: str, schema_version: int) -> None:
    if (event_type, schema_version) != ("ResultCommitted", 1):
        raise ValueError(f"unsupported result event: {event_type}.v{schema_version}")


async def source_revision_for(connection: AsyncConnection, context: Context) -> int:
    cursor = await connection.execute(
        """
        SELECT source_revision FROM context_revisions
        WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
        """,
        context,
    )
    row = await cursor.fetchone()
    return int(row[0]) if row is not None else 0


async def advance_context(connection: AsyncConnection, context: Context) -> int:
    """Advance one context inside the caller's result transaction."""
    cursor = await connection.execute(
        """
        INSERT INTO context_revisions
            (symbol, timeframe, dataset_start, dataset_end, source_revision)
        VALUES (%s, %s, %s, %s, 1)
        ON CONFLICT (symbol, timeframe, dataset_start, dataset_end)
        DO UPDATE SET source_revision = context_revisions.source_revision + 1
        RETURNING source_revision
        """,
        context,
    )
    row = await cursor.fetchone()
    assert row is not None
    return int(row[0])


class ResultEventRepository:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def commit(
        self,
        run_id: UUID,
        candidate_index: int,
        experiment_id: UUID,
        context: Context,
    ) -> int:
        """Must be called after an accepted experiment insert in the fenced transaction."""
        revision = await advance_context(self._connection, context)
        await self._connection.execute(
            """
            INSERT INTO result_outbox (
                event_id, event_type, schema_version, run_id, candidate_index,
                experiment_id, symbol, timeframe, dataset_start, dataset_end,
                source_revision, occurred_at
            ) VALUES (%s, 'ResultCommitted', 1, %s, %s, %s, %s, %s, %s, %s, %s, now())
            """,
            (uuid4(), run_id, candidate_index, experiment_id, *context, revision),
        )
        return revision
