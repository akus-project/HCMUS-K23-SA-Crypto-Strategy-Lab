"""PostgreSQL materialization and context-scoped leaderboard reads."""

from __future__ import annotations

import json
from datetime import datetime

from psycopg import AsyncConnection

from lab.backtest.evaluation import Metrics
from lab.leaderboard.models import LeaderboardEntry
from lab.leaderboard.ranking import DEFAULT_SCORE, LeaderboardScore, SortMetric, rank_entries

LEADERBOARD_UPDATED_CHANNEL = "leaderboard_updated"


class LeaderboardRepository:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def refresh_context(
        self,
        symbol: str,
        timeframe: str,
        dataset_start: datetime,
        dataset_end: datetime,
        *,
        owner_id: str = "legacy:quarantine",
        formula: LeaderboardScore = DEFAULT_SCORE,
    ) -> None:
        context = (symbol, timeframe, dataset_start, dataset_end)
        async with self._connection.transaction():
            await self._connection.execute(
                """
                SELECT pg_advisory_xact_lock(hashtextextended(concat_ws(
                    '|', 'leaderboard', %s::text, %s::text, %s::text,
                    extract(epoch FROM %s::timestamptz), extract(epoch FROM %s::timestamptz)
                ), 0))
                """,
                (owner_id, *context),
            )
            writer_row = await (
                await self._connection.execute(
                    """
                    SELECT rank_writer FROM context_revisions
                    WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                      AND dataset_start = %s AND dataset_end = %s
                    """,
                    (owner_id, *context),
                )
            ).fetchone()
            if writer_row is not None and writer_row[0] == "projector":
                return
            cursor = await self._connection.execute(
                """
                SELECT id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                       strategy_definition_id, strategy_version, combination, metrics, completed_at
                FROM experiments
                WHERE status = 'completed' AND owner_id = %s
                  AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                (owner_id, *context),
            )
            entries: list[LeaderboardEntry] = []
            for row in await cursor.fetchall():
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
            ranked = rank_entries(entries, formula=formula)
            await self._connection.execute(
                """
                DELETE FROM leaderboard_entries
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                (owner_id, *context),
            )
            for rank, entry in enumerate(ranked, start=1):
                await self._connection.execute(
                    """
                    INSERT INTO leaderboard_entries (
                        experiment_id, owner_id, symbol, timeframe, dataset_start, dataset_end,
                        score, rank, completed_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        entry.experiment_id,
                        owner_id,
                        entry.symbol,
                        entry.timeframe,
                        entry.dataset_start,
                        entry.dataset_end,
                        entry.score,
                        rank,
                        entry.completed_at,
                    ),
                )

            await self._connection.execute(
                "SELECT pg_notify(%s, %s)",
                (
                    LEADERBOARD_UPDATED_CHANNEL,
                    json.dumps(
                        {
                            "owner_id": owner_id,
                            "symbol": symbol,
                            "timeframe": timeframe,
                            "start": dataset_start.isoformat(),
                            "end": dataset_end.isoformat(),
                        }
                    ),
                ),
            )

    async def entries(
        self,
        symbol: str,
        timeframe: str,
        dataset_start: datetime,
        dataset_end: datetime,
        *,
        owner_id: str = "legacy:quarantine",
        sort_by: SortMetric = "score",
        descending: bool | None = None,
        limit: int = 10,
        formula: LeaderboardScore | None = None,
    ) -> list[LeaderboardEntry]:
        cursor = await self._connection.execute(
            """
            SELECT leaderboard.experiment_id, experiment.symbol, experiment.timeframe,
                   experiment.dataset_start, experiment.dataset_end, experiment.dataset_hash,
                   experiment.strategy_definition_id, experiment.strategy_version,
                   experiment.combination, experiment.metrics, leaderboard.completed_at,
                   leaderboard.score
            FROM leaderboard_entries AS leaderboard
            JOIN experiments AS experiment ON experiment.id = leaderboard.experiment_id
            WHERE leaderboard.owner_id = %s
              AND experiment.owner_id = leaderboard.owner_id
              AND leaderboard.symbol = %s AND leaderboard.timeframe = %s
              AND leaderboard.dataset_start = %s AND leaderboard.dataset_end = %s
            ORDER BY leaderboard.rank
            """,
            (owner_id, symbol, timeframe, dataset_start, dataset_end),
        )
        entries: list[LeaderboardEntry] = []
        for row in await cursor.fetchall():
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
                        score=row[11],
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return rank_entries(
            entries, sort_by=sort_by, descending=descending, limit=limit, formula=formula
        )
