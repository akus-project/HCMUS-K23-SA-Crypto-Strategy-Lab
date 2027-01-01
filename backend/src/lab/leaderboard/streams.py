"""Redis Streams outbox relay, consumer-group projector, quarantine, and cutover."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from psycopg import AsyncConnection
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from lab.backtest.evaluation import Metrics
from lab.leaderboard.models import LeaderboardEntry
from lab.leaderboard.persistence import LEADERBOARD_UPDATED_CHANNEL
from lab.leaderboard.ranking import rank_entries
from lab.leaderboard.shadow import MAX_CONTEXT_EXPERIMENTS, ShadowProjector
from lab.search.result_events import Context, require_supported_version

RESULT_STREAM_KEY = "lab:result-events"
PROJECTOR_GROUP = "leaderboard-projectors"
STREAM_MAXLEN = 10000
RELAY_LEASE_SECONDS = 30
RELAY_BATCH_SIZE = 50
PENDING_RECLAIM_MS = 5000


class OutboxRelay:
    def __init__(self, connection: AsyncConnection, redis_client: Redis) -> None:
        self._connection = connection
        self._redis = redis_client

    async def relay_once(
        self,
        worker_id: str,
        *,
        batch_size: int = RELAY_BATCH_SIZE,
        fail_after_xadd: bool = False,
        now: datetime | None = None,
    ) -> int:
        """Lease unpublished outbox pointers, publish to Redis Streams, then mark published."""
        current = now or datetime.now(UTC)
        lease_until = current + timedelta(seconds=RELAY_LEASE_SECONDS)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT event_id, event_type, schema_version, owner_id,
                       symbol, timeframe, dataset_start, dataset_end, source_revision
                FROM result_outbox
                WHERE published_at IS NULL
                  AND (lease_expires_at IS NULL OR lease_expires_at <= %s)
                ORDER BY occurred_at, event_id
                FOR UPDATE SKIP LOCKED
                LIMIT %s
                """,
                (current, batch_size),
            )
            rows = await cursor.fetchall()
            if not rows:
                return 0
            event_ids = [row[0] for row in rows]
            await self._connection.execute(
                """
                UPDATE result_outbox
                SET lease_owner = %s,
                    lease_expires_at = %s,
                    delivery_attempts = delivery_attempts + 1
                WHERE event_id = ANY(%s)
                """,
                (worker_id, lease_until, event_ids),
            )

        published = 0
        for row in rows:
            event_id, event_type, schema_version, owner_id, symbol, tf, start, end, rev = row
            entry_id = await self._redis.xadd(
                RESULT_STREAM_KEY,
                {
                    "event_id": str(event_id),
                    "event_type": str(event_type),
                    "schema_version": str(schema_version),
                    "owner_id": str(owner_id),
                    "symbol": str(symbol),
                    "timeframe": str(tf),
                    "dataset_start": start.isoformat(),
                    "dataset_end": end.isoformat(),
                    "source_revision": str(rev),
                },
                maxlen=STREAM_MAXLEN,
                approximate=True,
            )
            if fail_after_xadd:
                raise RuntimeError("simulated relay crash after XADD")
            await self._connection.execute(
                """
                UPDATE result_outbox
                SET published_at = %s,
                    stream_entry_id = %s,
                    lease_owner = NULL,
                    lease_expires_at = NULL
                WHERE event_id = %s
                """,
                (datetime.now(UTC), str(entry_id), event_id),
            )
            published += 1
        return published


class StreamsProjector:
    def __init__(self, connection: AsyncConnection, redis_client: Redis) -> None:
        self._connection = connection
        self._redis = redis_client

    async def ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(
                RESULT_STREAM_KEY, PROJECTOR_GROUP, id="0-0", mkstream=True
            )
        except ResponseError as error:
            if "BUSYGROUP" not in str(error):
                raise

    async def consume_once(
        self,
        consumer_name: str,
        *,
        count: int = 10,
        min_idle_ms: int = PENDING_RECLAIM_MS,
    ) -> int:
        """Reclaim stale pending messages first, then read new messages from the group."""
        await self.ensure_group()
        reclaimed = await self._redis.xautoclaim(
            RESULT_STREAM_KEY,
            PROJECTOR_GROUP,
            consumer_name,
            min_idle_time=min_idle_ms,
            start_id="0-0",
            count=count,
        )
        messages: list[tuple[str, dict[str, str]]] = list(reclaimed[1]) if reclaimed else []
        if len(messages) < count:
            read = await self._redis.xreadgroup(
                PROJECTOR_GROUP,
                consumer_name,
                {RESULT_STREAM_KEY: ">"},
                count=count - len(messages),
            )
            for _stream, entries in read:
                messages.extend(entries)

        processed = 0
        for entry_id, fields in messages:
            await self._handle_entry(fields)
            await self._redis.xack(RESULT_STREAM_KEY, PROJECTOR_GROUP, entry_id)
            processed += 1
        return processed

    async def reconcile_once(self) -> int:
        """Rebuild any stale owner contexts directly from PostgreSQL."""
        rebuilt = 0
        while await self._reconcile_one_context():
            rebuilt += 1
        return rebuilt

    async def redrive_quarantined(self, event_id: UUID) -> bool:
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                UPDATE result_outbox_quarantine
                SET redriven_at = now()
                WHERE event_id = %s AND redriven_at IS NULL
                RETURNING owner_id, symbol, timeframe, dataset_start, dataset_end
                """,
                (event_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                return False
            await self._connection.execute(
                """
                UPDATE result_outbox
                SET published_at = NULL, lease_owner = NULL, lease_expires_at = NULL
                WHERE event_id = %s
                """,
                (event_id,),
            )
            await self._connection.execute(
                """
                UPDATE context_revisions
                SET projection_error = NULL
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                tuple(row),
            )
        return True

    async def _handle_entry(self, fields: dict[str, str]) -> None:
        event_id = UUID(fields["event_id"])
        event_type = fields["event_type"]
        schema_version = int(fields["schema_version"])
        owner_id = fields["owner_id"]
        context: Context = (
            fields["symbol"],
            fields["timeframe"],
            datetime.fromisoformat(fields["dataset_start"]),
            datetime.fromisoformat(fields["dataset_end"]),
        )
        try:
            require_supported_version(event_type, schema_version)
        except ValueError:
            async with self._connection.transaction():
                await self._connection.execute(
                    """
                    INSERT INTO result_outbox_quarantine (
                        event_id, owner_id, symbol, timeframe, dataset_start, dataset_end, reason
                    ) VALUES (%s, %s, %s, %s, %s, %s, 'unsupported_result_event')
                    ON CONFLICT (event_id) DO NOTHING
                    """,
                    (event_id, owner_id, *context),
                )
                await self._connection.execute(
                    """
                    UPDATE context_revisions
                    SET projection_error = 'unsupported_result_event', last_attempt_at = now()
                    WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                      AND dataset_start = %s AND dataset_end = %s
                    """,
                    (owner_id, *context),
                )
            return

        await self._project_owner_context(owner_id, context)

    async def _reconcile_one_context(self) -> bool:
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT owner_id, symbol, timeframe, dataset_start, dataset_end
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
            owner_id = str(selected[0])
            context: Context = (selected[1], selected[2], selected[3], selected[4])
        return await self._project_owner_context(owner_id, context)

    async def _project_owner_context(self, owner_id: str, context: Context) -> bool:
        async with self._connection.transaction():
            await self._connection.execute(
                """
                SELECT pg_advisory_xact_lock(hashtextextended(concat_ws(
                    '|', 'projector', %s::text, %s::text, %s::text,
                    extract(epoch FROM %s::timestamptz), extract(epoch FROM %s::timestamptz)
                ), 0))
                """,
                (owner_id, *context),
            )
            rev_cursor = await self._connection.execute(
                """
                SELECT source_revision, historical_count, projected_revision, rank_writer
                FROM context_revisions
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                FOR UPDATE
                """,
                (owner_id, *context),
            )
            rev_row = await rev_cursor.fetchone()
            if rev_row is None:
                return False
            source_revision = int(rev_row[0])
            historical_count = int(rev_row[1])
            projected_revision = int(rev_row[2])
            rank_writer = str(rev_row[3])
            if projected_revision >= source_revision:
                return False

            unsupported = await self._connection.execute(
                """
                SELECT event_id, event_type, schema_version FROM result_outbox
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                  AND source_revision > %s AND source_revision <= %s
                  AND (event_type <> 'ResultCommitted' OR schema_version <> 1)
                LIMIT 1
                """,
                (owner_id, *context, historical_count, source_revision),
            )
            unknown = await unsupported.fetchone()
            if unknown is not None:
                await self._connection.execute(
                    """
                    INSERT INTO result_outbox_quarantine (
                        event_id, owner_id, symbol, timeframe, dataset_start, dataset_end, reason
                    ) VALUES (%s, %s, %s, %s, %s, %s, 'unsupported_result_event')
                    ON CONFLICT (event_id) DO NOTHING
                    """,
                    (unknown[0], owner_id, *context),
                )
                await self._connection.execute(
                    """
                    UPDATE context_revisions
                    SET projection_error = 'unsupported_result_event', last_attempt_at = now()
                    WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                      AND dataset_start = %s AND dataset_end = %s
                    """,
                    (owner_id, *context),
                )
                return True

            exp_cursor = await self._connection.execute(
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
            rows = await exp_cursor.fetchall()
            if len(rows) > MAX_CONTEXT_EXPERIMENTS:
                await ShadowProjector(self._connection)._record_error(
                    owner_id, context, "context_trial_limit_exceeded"
                )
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

            if rank_writer == "projector":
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
                            *context,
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
                                "symbol": context[0],
                                "timeframe": context[1],
                                "start": context[2].isoformat(),
                                "end": context[3].isoformat(),
                            }
                        ),
                    ),
                )

            await self._connection.execute(
                """
                UPDATE context_revisions
                SET projected_revision = %s, projection_error = NULL, last_attempt_at = now()
                WHERE owner_id = %s AND symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                (source_revision, owner_id, *context),
            )
            return True


async def switch_context_writer(
    connection: AsyncConnection,
    owner_id: str,
    context: Context,
    writer: Literal["sync", "projector"],
) -> None:
    """Atomically transfer single-writer ownership between sync and projector after parity."""
    async with connection.transaction():
        cursor = await connection.execute(
            """
            SELECT source_revision, projected_revision, projection_error
            FROM context_revisions
            WHERE owner_id = %s AND symbol = %s AND timeframe = %s
              AND dataset_start = %s AND dataset_end = %s
            FOR UPDATE
            """,
            (owner_id, *context),
        )
        row = await cursor.fetchone()
        if row is None:
            raise ValueError("context_revisions row missing for writer cutover")
        if writer == "projector" and (row[0] != row[1] or row[2] is not None):
            raise ValueError("cannot cut over to projector while context is stale or errored")
        await connection.execute(
            """
            UPDATE context_revisions
            SET rank_writer = %s
            WHERE owner_id = %s AND symbol = %s AND timeframe = %s
              AND dataset_start = %s AND dataset_end = %s
            """,
            (writer, owner_id, *context),
        )
