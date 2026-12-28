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
        """Claim at most one stale context, rebuilding it atomically or recording an error."""
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT symbol, timeframe, dataset_start, dataset_end,
                       source_revision, historical_count
                FROM context_revisions
                WHERE source_revision > projected_revision
                  AND (projection_error IS NULL OR
                       last_attempt_at < now() - interval '5 seconds')
                ORDER BY last_attempt_at ASC NULLS FIRST,
                         symbol, timeframe, dataset_start, dataset_end
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            )
            selected = await cursor.fetchone()
            if selected is None:
                return False
            context: Context = (selected[0], selected[1], selected[2], selected[3])
            revision: int = selected[4]
            historical_count: int = selected[5]
            unsupported = await self._connection.execute(
                """
                SELECT event_type, schema_version FROM result_outbox
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                  AND source_revision > %s AND source_revision <= %s
                  AND (event_type <> 'ResultCommitted' OR schema_version <> 1)
                LIMIT 1
                """,
                (*context, historical_count, revision),
            )
            unknown = await unsupported.fetchone()
            if unknown is not None:
                try:
                    require_supported_version(unknown[0], unknown[1])
                except ValueError:
                    await self._record_error(context, "unsupported_result_event")
                    return True

            experiments = await self._connection.execute(
                """
                SELECT id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                       strategy_definition_id, strategy_version, combination, metrics, completed_at
                FROM experiments
                WHERE status = 'completed' AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                ORDER BY id LIMIT %s
                """,
                (*context, MAX_CONTEXT_EXPERIMENTS + 1),
            )
            rows = await experiments.fetchall()
            if len(rows) > MAX_CONTEXT_EXPERIMENTS:
                await self._record_error(context, "context_trial_limit_exceeded")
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
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                """,
                context,
            )
            for rank, entry in enumerate(ranked, start=1):
                await self._connection.execute(
                    """
                    INSERT INTO shadow_leaderboard_entries (
                        experiment_id, symbol, timeframe, dataset_start, dataset_end,
                        score, rank, completed_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        entry.experiment_id,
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
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                """,
                (revision, *context),
            )
            return True

    async def _record_error(self, context: Context, error: str) -> None:
        await self._connection.execute(
            """
            UPDATE context_revisions
            SET projection_error = %s, last_attempt_at = now()
            WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
            """,
            (error, *context),
        )


class ShadowReader:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def status(
        self, context: Context
    ) -> tuple[int, int, str | None, list[tuple[UUID, int, float, datetime]]]:
        """Read bounded staged rows; the caller owns comparison snapshot isolation."""
        async with self._connection.transaction():
            state = await self._connection.execute(
                """
                SELECT source_revision, projected_revision, projection_error
                FROM context_revisions
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                """,
                context,
            )
            row = await state.fetchone()
            entries = await self._connection.execute(
                """
                SELECT experiment_id, rank, score, completed_at
                FROM shadow_leaderboard_entries
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                ORDER BY rank LIMIT %s
                """,
                (*context, MAX_CONTEXT_EXPERIMENTS + 1),
            )
            stored = await entries.fetchall()
            error = "shadow_row_limit_exceeded" if len(stored) > MAX_CONTEXT_EXPERIMENTS else None
            return (
                int(row[0]) if row else 0,
                int(row[1]) if row else 0,
                error or (row[2] if row else None),
                stored[:MAX_CONTEXT_EXPERIMENTS],
            )
