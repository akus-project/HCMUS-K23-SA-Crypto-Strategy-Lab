"""Durable, pointer-only accepted search results and context source revisions."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from psycopg import AsyncConnection

Context = tuple[str, str, datetime, datetime]


def require_supported_version(event_type: str, schema_version: int) -> None:
    if (event_type, schema_version) != ("ResultCommitted", 1):
        raise ValueError(f"unsupported result event: {event_type}.v{schema_version}")


async def advance_context(
    connection: AsyncConnection,
    context: Context,
    *,
    owner_id: str = "legacy:quarantine",
) -> int:
    """Advance one owner-scoped context inside the caller's result transaction."""
    cursor = await connection.execute(
        """
        INSERT INTO context_revisions
            (owner_id, symbol, timeframe, dataset_start, dataset_end, source_revision)
        VALUES (%s, %s, %s, %s, %s, 1)
        ON CONFLICT (owner_id, symbol, timeframe, dataset_start, dataset_end)
        DO UPDATE SET source_revision = context_revisions.source_revision + 1
        RETURNING source_revision
        """,
        (owner_id, *context),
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
        owner_cursor = await self._connection.execute(
            """
            SELECT r.owner_id
            FROM search_runs AS r
            JOIN experiments AS e ON e.id = %s AND e.owner_id = r.owner_id
            WHERE r.id = %s
            """,
            (experiment_id, run_id),
        )
        owner_row = await owner_cursor.fetchone()
        if owner_row is None:
            raise ValueError("result owner ancestry is missing or mismatched")
        owner_id = str(owner_row[0])
        revision = await advance_context(self._connection, context, owner_id=owner_id)
        cursor = await self._connection.execute(
            """
            INSERT INTO result_outbox (
                event_id, event_type, schema_version, run_id, candidate_index,
                experiment_id, symbol, timeframe, dataset_start, dataset_end,
                source_revision, occurred_at, owner_id
            )
            VALUES (%s, 'ResultCommitted', 1, %s, %s, %s, %s, %s, %s, %s, %s, now(), %s)
            """,
            (uuid4(), run_id, candidate_index, experiment_id, *context, revision, owner_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("result owner ancestry is missing or mismatched")
        return revision
