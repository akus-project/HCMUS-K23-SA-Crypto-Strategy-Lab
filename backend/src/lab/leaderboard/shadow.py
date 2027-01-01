"""Bounded PostgreSQL-only rank projection, independent of visible leaderboard writes."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from psycopg import AsyncConnection

from lab.backtest.evaluation import Metrics
from lab.leaderboard.models import LeaderboardEntry
from lab.leaderboard.ranking import rank_entries
from lab.search.result_events import Context, require_supported_version

MAX_CONTEXT_EXPERIMENTS = 1000


class ShadowProjector:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def project_once(self) -> bool:
        """Claim at most one stale owner context, rebuilding it atomically or recording an error."""
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT owner_id, symbol, timeframe, dataset_start, dataset_end,
                       source_revision, historical_count
                FROM context_revisions
                WHERE source_revision > projected_revision
                  AND (projection_error IS NULL OR
                       last_attempt_at < now() - interval '5 seconds')
                ORDER BY last_attempt_at ASC NULLS FIRST,
                         owner_id, symbol, timeframe, dataset_start, dataset_end
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            )
            selected = await cursor.fetchone()
            if selected is None:
                return False
            owner_id: str = selected[0]
            context: Context = (selected[1], selected[2], selected[3], selected[4])
            revision: int = selected[5]
            historical_count: int = selected[6]
            unsupported = await self._connection.execute(
                """
                SELECT event_type, schema_version FROM result_outbox
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                  AND source_revision > %s AND source_revision <= %s
                  AND (event_type <> 'ResultCommitted' OR schema_version <> 1)
                LIMIT 1
                """,
                (owner_id, *context, historical_count, revision),
            )
            unknown = await unsupported.fetchone()
            if unknown is not None:
                try:
                    require_supported_version(unknown[0], unknown[1])
                except ValueError:
                    await self._record_error(owner_id, context, "unsupported_result_event")
                    return True

            experiments = await self._connection.execute(
                """
                SELECT id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                       strategy_definition_id, strategy_version, combination, metrics, completed_at
                FROM experiments
                WHERE status = 'completed' AND owner_id = %s
                  AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                ORDER BY id LIMIT %s
                """,
                (owner_id, *context, MAX_CONTEXT_EXPERIMENTS + 1),
            )
            rows = await experiments.fetchall()
            if len(rows) > MAX_CONTEXT_EXPERIMENTS:
                await self._record_error(owner_id, context, "context_trial_limit_exceeded")
                return True
            entries: list[LeaderboardEntry] = []
            for row in rows:
                try:
                    entries.append(
                        LeaderboardEntry(
                            experiment_id=row[0],
                            symbol=row[1],
                            timeframe=row[2],
                            dataset_start=row[3],
                            dataset_end=row[4],
                            dataset_hash=row[5],
                            strategy_definition_id=row[6],
                            strategy_version=row[7],
                            parameters=row[8]["parameters"],
                            completed_at=row[10],
                            metrics=Metrics(**row[9]),
                        )
                    )
                except (KeyError, TypeError, ValueError):
                    continue
            ranked = rank_entries(entries)
            await self._connection.execute(
                """
                DELETE FROM shadow_leaderboard_entries
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                (owner_id, *context),
            )
            for rank, entry in enumerate(ranked, start=1):
                await self._connection.execute(
                    """
                    INSERT INTO shadow_leaderboard_entries (
                        experiment_id, owner_id, symbol, timeframe, dataset_start, dataset_end,
                        score, rank, completed_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        entry.experiment_id,
                        owner_id,
                        *context,
                        entry.score,
                        rank,
                        entry.completed_at,
                    ),
                )
            await self._connection.execute(
                """
                UPDATE context_revisions
                SET projected_revision = %s, projection_error = NULL, last_attempt_at = now()
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                (revision, owner_id, *context),
            )
            return True

    async def _record_error(self, owner_id: str, context: Context, error: str) -> None:
        await self._connection.execute(
            """
            UPDATE context_revisions
            SET projection_error = %s, last_attempt_at = now()
            WHERE owner_id = %s AND symbol = %s AND timeframe = %s
              AND dataset_start = %s AND dataset_end = %s
            """,
            (error, owner_id, *context),
        )


class ShadowReader:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def status(
        self, context: Context, *, owner_id: str = "legacy:quarantine"
    ) -> tuple[int, int, str | None, list[tuple[UUID, int, float, datetime]]]:
        """Read bounded owner-scoped staged rows; caller owns comparison snapshot isolation."""
        async with self._connection.transaction():
            state = await self._connection.execute(
                """
                SELECT source_revision, projected_revision, projection_error
                FROM context_revisions
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                (owner_id, *context),
            )
            row = await state.fetchone()
            entries = await self._connection.execute(
                """
                SELECT experiment_id, rank, score, completed_at
                FROM shadow_leaderboard_entries
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                ORDER BY rank LIMIT %s
                """,
                (owner_id, *context, MAX_CONTEXT_EXPERIMENTS + 1),
            )
            stored = await entries.fetchall()
            error = "shadow_row_limit_exceeded" if len(stored) > MAX_CONTEXT_EXPERIMENTS else None
            return (
                int(row[0]) if row else 0,
                int(row[1]) if row else 0,
                error or (row[2] if row else None),
                stored[:MAX_CONTEXT_EXPERIMENTS],
            )
