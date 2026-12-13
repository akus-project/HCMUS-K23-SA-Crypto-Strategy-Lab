"""Database-backed claims for the isolated historical trace worker slot."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal, cast
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from psycopg import AsyncConnection
from psycopg.types.json import Json

from lab.backtest.experiments import ExperimentInput
from lab.backtest.trace import TraceUnavailable, TraceUnavailableReason, _verify_dataset
from lab.market.models import Candle
from lab.market.scope import TIMEFRAME_MINUTES
from lab.search.queue import LEASE_SECONDS, MAX_ATTEMPTS, RETRY_DELAYS_SECONDS
from lab.trace.persistence import (
    MAX_ARTIFACT_BYTES,
    MAX_PAGE_BYTES,
    MAX_RETAINED_BYTES,
    PAGE_SIZE,
    PostgresTraceRepository,
    _canonical_size,
    _expected_candle_count,
    _inputs_payload,
    _status_payload,
    _wire_candles,
)

TRACE_JOB_CLASS: Literal["trace_build"] = "trace_build"


class TraceLeaseLost(Exception):
    """The caller no longer owns the current trace attempt."""


@dataclass(frozen=True, slots=True)
class TraceBuildJob:
    id: UUID
    experiment_id: UUID
    generation: int
    attempts: int
    fencing_token: int
    lock_owner: str
    lease_expires_at: datetime
    job_class: Literal["trace_build"] = TRACE_JOB_CLASS


class PostgresTraceQueue:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def reclaim_expired_in_transaction(self, *, now: datetime) -> None:
        cursor = await self._connection.execute(
            """
            SELECT 1 FROM trace_jobs
            WHERE state = 'running' AND lease_expires_at <= %s
            LIMIT 1
            """,
            (now,),
        )
        if await cursor.fetchone() is None:
            return

        budget_cursor = await self._connection.execute(
            "SELECT 1 FROM trace_storage_budget WHERE id = 1 FOR UPDATE"
        )
        if await budget_cursor.fetchone() is None:
            raise RuntimeError("trace storage budget row is missing")
        cursor = await self._connection.execute(
            """
            SELECT id, experiment_id, generation, attempts, reservation_bytes,
                   retained_bytes, record_reserved
            FROM trace_jobs
            WHERE state = 'running' AND lease_expires_at <= %s
            ORDER BY lease_expires_at, id
            FOR UPDATE SKIP LOCKED
            """,
            (now,),
        )
        for (
            job_id,
            experiment_id,
            generation,
            attempts,
            reservation_bytes,
            retained_bytes,
            record_reserved,
        ) in await cursor.fetchall():
            await self._connection.execute(
                """
                DELETE FROM trace_staging_pages
                WHERE job_id = %s AND generation = %s AND attempt = %s
                """,
                (job_id, generation, attempts),
            )
            if attempts < MAX_ATTEMPTS:
                await self._connection.execute(
                    """
                    UPDATE trace_jobs SET state = 'queued', run_after = %s,
                        lock_owner = NULL, lease_expires_at = NULL,
                        fencing_token = fencing_token + 1
                    WHERE id = %s
                    """,
                    (
                        now + timedelta(seconds=RETRY_DELAYS_SECONDS[attempts]),
                        job_id,
                    ),
                )
                continue

            inputs = await PostgresTraceRepository(self._connection)._get_inputs(experiment_id)
            payload = _status_payload(experiment_id, inputs, "failed")
            payload["error"] = "trace_failed"
            new_retained_bytes = _canonical_size(jsonable_encoder(payload))
            await self._connection.execute(
                """
                UPDATE trace_jobs SET state = 'failed', result_status = 'failed',
                    reason = NULL, failure_code = 'trace_failed', reservation_bytes = 0,
                    retained_bytes = %s, record_reserved = false,
                    lock_owner = NULL, lease_expires_at = NULL, completed_at = %s,
                    fencing_token = fencing_token + 1
                WHERE id = %s
                """,
                (new_retained_bytes, now, job_id),
            )
            await self._connection.execute(
                """
                UPDATE trace_storage_budget SET
                    reserved_bytes = reserved_bytes - %s,
                    retained_bytes = retained_bytes - %s + %s,
                    reserved_records = reserved_records - %s,
                    retained_records = retained_records + %s
                WHERE id = 1
                """,
                (
                    reservation_bytes,
                    retained_bytes,
                    new_retained_bytes,
                    int(record_reserved),
                    int(record_reserved),
                ),
            )

    async def claim_in_transaction(self, worker_id: str, *, now: datetime) -> TraceBuildJob | None:
        cursor = await self._connection.execute(
            """
            SELECT id, experiment_id, generation, attempts, fencing_token
            FROM trace_jobs
            WHERE state = 'queued' AND run_after <= %s
            ORDER BY run_after, created_at, id
            FOR UPDATE SKIP LOCKED
            LIMIT 1
            """,
            (now,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
        cursor = await self._connection.execute(
            """
            UPDATE trace_jobs SET state = 'running', attempts = attempts + 1,
                lock_owner = %s, lease_expires_at = %s, fencing_token = fencing_token + 1,
                started_at = %s
            WHERE id = %s
            RETURNING attempts, fencing_token
            """,
            (worker_id, lease_expires_at, now, row[0]),
        )
        claim = await cursor.fetchone()
        if claim is None:
            return None
        await self._connection.execute(
            """
            DELETE FROM trace_staging_pages
            WHERE job_id = %s AND (
                generation <> %s OR attempt <> %s
            )
            """,
            (row[0], row[2], claim[0]),
        )
        return TraceBuildJob(
            id=row[0],
            experiment_id=row[1],
            generation=row[2],
            attempts=claim[0],
            fencing_token=claim[1],
            lock_owner=worker_id,
            lease_expires_at=lease_expires_at,
        )

    async def stage_page(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        page_index: int,
        page_count: int,
        symbol: str,
        timeframe: str,
        dataset_start: datetime,
        dataset_end: datetime,
        dataset_hash: str,
        candles: list[dict[str, object]],
        points: list[dict[str, object]],
        candle_payload_bytes: int,
        point_payload_bytes: int,
    ) -> None:
        async with self._connection.transaction():
            if not await self._owns_lease_in_transaction(job, worker_id=worker_id):
                raise TraceLeaseLost
            await self._connection.execute(
                """
                INSERT INTO trace_staging_pages (
                    job_id, generation, attempt, page_index, symbol, timeframe,
                    dataset_start, dataset_end, dataset_hash, page_count, page_size,
                    candles, points, candle_payload_bytes, point_payload_bytes
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    job.id,
                    job.generation,
                    job.attempts,
                    page_index,
                    symbol,
                    timeframe,
                    dataset_start,
                    dataset_end,
                    dataset_hash,
                    page_count,
                    PAGE_SIZE,
                    Json(candles),
                    Json(points),
                    candle_payload_bytes,
                    point_payload_bytes,
                ),
            )

    async def discard_attempt(self, job: TraceBuildJob) -> None:
        async with self._connection.transaction():
            await self._connection.execute(
                """
                DELETE FROM trace_staging_pages
                WHERE job_id = %s AND generation = %s AND attempt = %s
                """,
                (job.id, job.generation, job.attempts),
            )

    async def complete_unavailable(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        reason: TraceUnavailableReason,
        now: datetime | None = None,
    ) -> bool:
        return await self._complete_terminal(
            job,
            worker_id=worker_id,
            now=now or datetime.now(UTC),
            result_status="unavailable",
            reason=reason.value,
            failure_code=None,
        )

    async def complete_failed(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        failure_code: str,
        now: datetime | None = None,
    ) -> bool:
        return await self._complete_terminal(
            job,
            worker_id=worker_id,
            now=now or datetime.now(UTC),
            result_status="failed",
            reason=None,
            failure_code=failure_code,
        )

    async def publish(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        manifest: dict[str, object],
        deadline_at: datetime,
        now: datetime | None = None,
    ) -> bool:
        published_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            budget_cursor = await self._connection.execute(
                """
                SELECT reserved_bytes, retained_bytes, reserved_records, retained_records
                FROM trace_storage_budget WHERE id = 1 FOR UPDATE
                """
            )
            budget = await budget_cursor.fetchone()
            if budget is None:
                raise RuntimeError("trace storage budget row is missing")
            cursor = await self._connection.execute(
                """
                SELECT reservation_bytes, retained_bytes, record_reserved
                FROM trace_jobs
                WHERE id = %s AND generation = %s AND attempts = %s
                  AND fencing_token = %s AND state = 'running' AND lock_owner = %s
                  AND lease_expires_at > %s
                FOR UPDATE
                """,
                (
                    job.id,
                    job.generation,
                    job.attempts,
                    job.fencing_token,
                    worker_id,
                    published_at,
                ),
            )
            trace_job = await cursor.fetchone()
            if trace_job is None or published_at > deadline_at:
                return False
            cursor = await self._connection.execute(
                """
                SELECT page_index, symbol, timeframe, dataset_start, dataset_end,
                       dataset_hash, page_count, page_size, candles, points,
                       candle_payload_bytes, point_payload_bytes
                FROM trace_staging_pages
                WHERE job_id = %s AND generation = %s AND attempt = %s
                ORDER BY page_index
                FOR UPDATE
                """,
                (job.id, job.generation, job.attempts),
            )
            staged = await cursor.fetchall()
            inputs = await PostgresTraceRepository(self._connection)._get_inputs(job.experiment_id)
            _verify_staged_pages(inputs, staged, manifest)
            artifact_id = UUID(str(manifest["artifact_id"]))
            page_count = cast(int, manifest["page_count"])
            point_count = cast(int, manifest["point_count"])
            manifest_payload = dict(manifest)
            manifest_payload.pop("artifact_id")
            manifest_bytes = _canonical_size(manifest_payload)
            status_payload = _status_payload(job.experiment_id, inputs, "available")
            status_payload.update(
                {
                    "page_size": PAGE_SIZE,
                    "page_count": page_count,
                    "point_count": point_count,
                    "dataset_hash": inputs.dataset_hash,
                    "candle_start": inputs.dataset_start,
                    "candle_end": inputs.dataset_end,
                }
            )
            status_bytes = _canonical_size(jsonable_encoder(status_payload))
            point_bytes = sum(row[11] for row in staged)
            artifact_bytes = (
                sum(
                    _page_size(
                        job.experiment_id,
                        inputs_payload=manifest_payload["inputs"],
                        dataset_hash=inputs.dataset_hash,
                        page_index=row[0],
                        page_count=page_count,
                        candles=row[8],
                        points=row[9],
                    )
                    for row in staged
                )
                + manifest_bytes
                + status_bytes
            )
            if artifact_bytes > MAX_ARTIFACT_BYTES:
                raise TraceUnavailable(TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE)
            cursor = await self._connection.execute(
                """
                INSERT INTO trace_artifacts (
                    id, experiment_id, symbol, timeframe, dataset_start, dataset_end,
                    dataset_hash, page_size, page_count, point_count, payload_bytes, manifest
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    artifact_id,
                    job.experiment_id,
                    inputs.symbol,
                    inputs.timeframe,
                    inputs.dataset_start,
                    inputs.dataset_end,
                    inputs.dataset_hash,
                    PAGE_SIZE,
                    page_count,
                    point_count,
                    artifact_bytes,
                    Json(manifest_payload),
                ),
            )
            new_candle_bytes = 0
            for row in staged:
                candle_cursor = await self._connection.execute(
                    """
                    INSERT INTO trace_candle_pages (
                        symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                        page_index, page_count, page_size, payload_bytes, candles
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    RETURNING payload_bytes
                    """,
                    (
                        row[1],
                        row[2],
                        row[3],
                        row[4],
                        row[5],
                        row[0],
                        row[6],
                        row[7],
                        row[10],
                        Json(row[8]),
                    ),
                )
                inserted = await candle_cursor.fetchone()
                if inserted is not None:
                    new_candle_bytes += inserted[0]
                else:
                    existing_cursor = await self._connection.execute(
                        """
                        SELECT page_count, page_size, candles
                        FROM trace_candle_pages
                        WHERE symbol = %s AND timeframe = %s AND dataset_start = %s
                          AND dataset_end = %s AND dataset_hash = %s AND page_index = %s
                        """,
                        (row[1], row[2], row[3], row[4], row[5], row[0]),
                    )
                    existing = await existing_cursor.fetchone()
                    if (
                        existing is None
                        or existing[0] != row[6]
                        or existing[1] != row[7]
                        or existing[2] != row[8]
                    ):
                        raise RuntimeError("stored candle snapshot identity collision")
                await self._connection.execute(
                    """
                    INSERT INTO trace_point_pages (artifact_id, page_index, points, payload_bytes)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (artifact_id, row[0], Json(row[9]), row[11]),
                )

            retained_bytes = point_bytes + manifest_bytes + status_bytes
            if (
                budget[1] - trace_job[1] + retained_bytes + new_candle_bytes > MAX_RETAINED_BYTES
                or artifact_bytes > MAX_ARTIFACT_BYTES
                or page_count != len(staged)
            ):
                raise TraceUnavailable(TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE)
            await self._connection.execute(
                """
                UPDATE trace_jobs SET state = 'succeeded', result_status = 'available',
                    reason = NULL, failure_code = NULL, reservation_bytes = 0,
                    retained_bytes = %s, record_reserved = false,
                    lock_owner = NULL, lease_expires_at = NULL, completed_at = %s,
                    fencing_token = fencing_token + 1
                WHERE id = %s
                """,
                (retained_bytes, published_at, job.id),
            )
            await self._connection.execute(
                """
                UPDATE trace_storage_budget SET
                    reserved_bytes = reserved_bytes - %s,
                    retained_bytes = retained_bytes - %s + %s + %s,
                    reserved_records = reserved_records - %s,
                    retained_records = retained_records + %s
                WHERE id = 1
                """,
                (
                    trace_job[0],
                    trace_job[1],
                    retained_bytes,
                    new_candle_bytes,
                    int(trace_job[2]),
                    int(trace_job[2]),
                ),
            )
            await self._connection.execute(
                """
                DELETE FROM trace_staging_pages
                WHERE job_id = %s AND generation = %s AND attempt = %s
                """,
                (job.id, job.generation, job.attempts),
            )
            return True

    async def renew(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        now: datetime | None = None,
    ) -> bool:
        renewed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                UPDATE trace_jobs SET lease_expires_at = %s
                WHERE id = %s AND generation = %s AND fencing_token = %s
                  AND state = 'running' AND lock_owner = %s
                  AND lease_expires_at > %s
                """,
                (
                    renewed_at + timedelta(seconds=LEASE_SECONDS),
                    job.id,
                    job.generation,
                    job.fencing_token,
                    worker_id,
                    renewed_at,
                ),
            )
            return cursor.rowcount == 1

    async def owns_lease(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        now: datetime | None = None,
    ) -> bool:
        observed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT 1 FROM trace_jobs
                WHERE id = %s AND generation = %s AND attempts = %s
                  AND fencing_token = %s AND state = 'running'
                  AND lock_owner = %s AND lease_expires_at > %s
                FOR UPDATE
                """,
                (
                    job.id,
                    job.generation,
                    job.attempts,
                    job.fencing_token,
                    worker_id,
                    observed_at,
                ),
            )
            return await cursor.fetchone() is not None

    async def retry(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        error: str,
        now: datetime | None = None,
    ) -> str | None:
        failed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            budget_cursor = await self._connection.execute(
                "SELECT reserved_bytes, retained_bytes, reserved_records "
                "FROM trace_storage_budget WHERE id = 1 FOR UPDATE"
            )
            budget = await budget_cursor.fetchone()
            if budget is None:
                raise RuntimeError("trace storage budget row is missing")
            cursor = await self._connection.execute(
                """
                SELECT attempts, reservation_bytes, retained_bytes, record_reserved
                FROM trace_jobs
                WHERE id = %s AND generation = %s AND fencing_token = %s
                  AND state = 'running' AND lock_owner = %s AND lease_expires_at > %s
                FOR UPDATE
                """,
                (
                    job.id,
                    job.generation,
                    job.fencing_token,
                    worker_id,
                    failed_at,
                ),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            attempts, reservation_bytes, previous_retained_bytes, record_reserved = row
            if attempts < MAX_ATTEMPTS:
                await self._connection.execute(
                    """
                    DELETE FROM trace_staging_pages
                    WHERE job_id = %s AND generation = %s AND attempt = %s
                    """,
                    (job.id, job.generation, job.attempts),
                )
                await self._connection.execute(
                    """
                    UPDATE trace_jobs SET state = 'queued', run_after = %s,
                        lock_owner = NULL, lease_expires_at = NULL,
                        fencing_token = fencing_token + 1
                    WHERE id = %s
                    """,
                    (
                        failed_at + timedelta(seconds=RETRY_DELAYS_SECONDS[attempts]),
                        job.id,
                    ),
                )
                return "queued"

            if not await self._complete_terminal(
                job,
                worker_id=worker_id,
                now=failed_at,
                result_status="failed",
                reason=None,
                failure_code="trace_failed",
            ):
                return None
            return "failed"

    async def _owns_lease_in_transaction(
        self, job: TraceBuildJob, *, worker_id: str, now: datetime | None = None
    ) -> bool:
        observed_at = now or datetime.now(UTC)
        cursor = await self._connection.execute(
            """
            SELECT 1 FROM trace_jobs
            WHERE id = %s AND generation = %s AND attempts = %s
              AND fencing_token = %s AND state = 'running' AND lock_owner = %s
              AND lease_expires_at > %s
            FOR UPDATE
            """,
            (
                job.id,
                job.generation,
                job.attempts,
                job.fencing_token,
                worker_id,
                observed_at,
            ),
        )
        return await cursor.fetchone() is not None

    async def _complete_terminal(
        self,
        job: TraceBuildJob,
        *,
        worker_id: str,
        now: datetime,
        result_status: Literal["unavailable", "failed"],
        reason: str | None,
        failure_code: str | None,
    ) -> bool:
        async with self._connection.transaction():
            budget_cursor = await self._connection.execute(
                """
                SELECT reserved_bytes, retained_bytes, reserved_records
                FROM trace_storage_budget WHERE id = 1 FOR UPDATE
                """
            )
            budget = await budget_cursor.fetchone()
            if budget is None:
                raise RuntimeError("trace storage budget row is missing")
            cursor = await self._connection.execute(
                """
                SELECT reservation_bytes, retained_bytes, record_reserved
                FROM trace_jobs
                WHERE id = %s AND generation = %s AND attempts = %s
                  AND fencing_token = %s AND state = 'running' AND lock_owner = %s
                  AND lease_expires_at > %s
                FOR UPDATE
                """,
                (
                    job.id,
                    job.generation,
                    job.attempts,
                    job.fencing_token,
                    worker_id,
                    now,
                ),
            )
            row = await cursor.fetchone()
            if row is None:
                return False
            inputs = await PostgresTraceRepository(self._connection)._get_inputs(job.experiment_id)
            payload = _status_payload(job.experiment_id, inputs, result_status)
            if reason is not None:
                payload["reason"] = reason
            if failure_code is not None:
                payload["error"] = failure_code
            retained_bytes = _canonical_size(jsonable_encoder(payload))
            await self._connection.execute(
                """
                UPDATE trace_jobs SET state = %s, result_status = %s,
                    reason = %s, failure_code = %s, reservation_bytes = 0,
                    retained_bytes = %s, record_reserved = false,
                    lock_owner = NULL, lease_expires_at = NULL,
                    completed_at = %s, fencing_token = fencing_token + 1
                WHERE id = %s
                """,
                (
                    "succeeded" if result_status == "unavailable" else "failed",
                    result_status,
                    reason,
                    failure_code,
                    retained_bytes,
                    now,
                    job.id,
                ),
            )
            await self._connection.execute(
                """
                DELETE FROM trace_staging_pages
                WHERE job_id = %s AND generation = %s AND attempt = %s
                """,
                (job.id, job.generation, job.attempts),
            )
            await self._connection.execute(
                """
                UPDATE trace_storage_budget SET
                    reserved_bytes = reserved_bytes - %s,
                    retained_bytes = retained_bytes - %s + %s,
                    reserved_records = reserved_records - %s,
                    retained_records = retained_records + %s
                WHERE id = 1
                """,
                (
                    row[0],
                    row[1],
                    retained_bytes,
                    int(row[2]),
                    int(row[2]),
                ),
            )
            return True


def _verify_staged_pages(
    inputs: ExperimentInput,
    staged: Sequence[tuple[object, ...]],
    manifest: dict[str, object],
) -> None:
    expected_count = _expected_candle_count(inputs)
    expected_pages = (expected_count + PAGE_SIZE - 1) // PAGE_SIZE
    if (
        expected_count <= 0
        or expected_count > 25_920
        or len(staged) != expected_pages
        or manifest.get("page_count") != expected_pages
        or manifest.get("page_size") != PAGE_SIZE
        or manifest.get("dataset_hash") != inputs.dataset_hash
        or manifest.get("point_count") != expected_count - 1
        or manifest.get("inputs") != jsonable_encoder(_inputs_payload(inputs))
    ):
        raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)

    candles: list[Candle] = []
    all_points: list[dict[str, object]] = []
    for page_index, row in enumerate(staged):
        (
            stored_index,
            symbol,
            timeframe,
            dataset_start,
            dataset_end,
            content_hash,
            page_count,
            page_size,
            candle_rows,
            point_rows,
            candle_bytes,
            point_bytes,
        ) = row
        candle_items = cast(list[dict[str, object]], candle_rows)
        point_items = cast(list[dict[str, object]], point_rows)
        if (
            stored_index != page_index
            or symbol != inputs.symbol
            or timeframe != inputs.timeframe
            or dataset_start != inputs.dataset_start
            or dataset_end != inputs.dataset_end
            or content_hash != inputs.dataset_hash
            or page_count != expected_pages
            or page_size != PAGE_SIZE
            or _canonical_size(candle_items) != candle_bytes
            or _canonical_size(point_items) != point_bytes
        ):
            raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)
        expected_page_size = min(PAGE_SIZE, expected_count - page_index * PAGE_SIZE)
        if len(candle_items) != expected_page_size:
            raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)
        for item in candle_items:
            candles.append(
                Candle(
                    symbol=str(item["symbol"]),
                    timeframe=str(item["timeframe"]),
                    open_time=_parse_datetime(item["open_time"]),
                    open=Decimal(str(item["open"])),
                    high=Decimal(str(item["high"])),
                    low=Decimal(str(item["low"])),
                    close=Decimal(str(item["close"])),
                    volume=Decimal(str(item["volume"])) if item["volume"] is not None else None,
                    is_final=bool(item["is_final"]),
                )
            )
        all_points.extend(point_items)
        if (
            _page_size(
                UUID(str(manifest["experiment_id"])),
                inputs_payload=manifest["inputs"],
                dataset_hash=inputs.dataset_hash,
                page_index=page_index,
                page_count=expected_pages,
                candles=candle_items,
                points=point_items,
            )
            > MAX_PAGE_BYTES
        ):
            raise TraceUnavailable(TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE)

    try:
        _verify_dataset(inputs, candles)
    except TraceUnavailable:
        raise
    expected_interval = timedelta(minutes=TIMEFRAME_MINUTES[inputs.timeframe])
    if len(all_points) != expected_count - 1:
        raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)
    for index, point in enumerate(all_points):
        candle = candles[index]
        next_candle = candles[index + 1]
        if (
            _parse_datetime(point["candle_open_time"]) != candle.open_time
            or _parse_datetime(point["signal_close_time"]) != candle.open_time + expected_interval
            or _parse_datetime(point["next_open_time"]) != next_candle.open_time
            or point["signal"] not in ("BUY", "SELL", "HOLD")
        ):
            raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)


def _page_size(
    experiment_id: UUID,
    *,
    inputs_payload: object,
    dataset_hash: str,
    page_index: int,
    page_count: int,
    candles: object,
    points: object,
) -> int:
    return _canonical_size(
        {
            "id": str(experiment_id),
            "experiment_id": str(experiment_id),
            "status": "available",
            "inputs": inputs_payload,
            "dataset_hash": dataset_hash,
            "page_index": page_index,
            "page_count": page_count,
            "page_size": PAGE_SIZE,
            "candles": _wire_candles(cast(list[dict[str, object]], candles)),
            "points": points,
        }
    )


def _parse_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
