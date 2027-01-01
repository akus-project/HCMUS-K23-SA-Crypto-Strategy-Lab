"""PostgreSQL persistence for explicitly requested experiment traces."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import fields
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast
from uuid import UUID, uuid4

from fastapi.encoders import jsonable_encoder
from psycopg import AsyncConnection

from lab.backtest.experiments import ExperimentInput
from lab.market.scope import TIMEFRAME_MINUTES
from lab.strategy.definitions import thaw

PAGE_SIZE = 1024
MAX_TRACE_CANDLES = 25_920
MAX_PAGE_BYTES = 1024 * 1024
MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
MAX_RETAINED_BYTES = 256 * 1024 * 1024
MAX_RETAINED_RECORDS = 256


class TraceSlotBusy(Exception):
    """Another experiment currently owns the single trace slot."""


class TraceStorageFull(Exception):
    """The retained-byte or experiment-record budget cannot reserve a build."""


class PostgresTraceRepository:
    def __init__(self, connection: AsyncConnection, *, owner_id: str | None = None) -> None:
        self._connection = connection
        self._owner_id = owner_id

    async def get_status(self, experiment_id: UUID) -> dict[str, object]:
        inputs = await self._get_inputs(experiment_id)
        cursor = await self._connection.execute(
            """
            SELECT id, state, result_status, reason, failure_code
            FROM trace_jobs WHERE experiment_id = %s
            """,
            (experiment_id,),
        )
        job = await cursor.fetchone()
        if job is None:
            return _status_payload(experiment_id, inputs, "not_requested")

        if job[2] == "available":
            return await self._available_status(experiment_id, inputs)
        if job[0] is not None and job[1] in ("queued", "running"):
            payload = _status_payload(experiment_id, inputs, "pending")
            payload["job_id"] = str(job[0])
            payload["status_url"] = f"/api/experiments/{experiment_id}/trace"
            return payload
        if job[2] == "unavailable":
            payload = _status_payload(experiment_id, inputs, "unavailable")
            payload["reason"] = job[3]
            return payload
        payload = _status_payload(experiment_id, inputs, "failed")
        payload["error"] = job[4] or "trace_failed"
        return payload

    async def request(self, experiment_id: UUID) -> tuple[int, dict[str, object]]:
        inputs = await self._get_inputs(experiment_id)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT reserved_bytes, retained_bytes, reserved_records, retained_records
                FROM trace_storage_budget WHERE id = 1 FOR UPDATE
                """
            )
            budget = await cursor.fetchone()
            if budget is None:
                raise RuntimeError("trace storage budget row is missing")

            cursor = await self._connection.execute(
                """
                SELECT id, generation, state, result_status, reason, failure_code,
                       reservation_bytes, retained_bytes, record_reserved
                FROM trace_jobs WHERE experiment_id = %s FOR UPDATE
                """,
                (experiment_id,),
            )
            job = await cursor.fetchone()
            cursor = await self._connection.execute(
                "SELECT id FROM trace_artifacts WHERE experiment_id = %s",
                (experiment_id,),
            )
            artifact = await cursor.fetchone()
            if artifact is not None:
                return 200, await self._available_status(experiment_id, inputs)

            if job is not None and job[2] in ("queued", "running"):
                payload = _status_payload(experiment_id, inputs, "pending")
                payload["job_id"] = str(job[0])
                payload["status_url"] = f"/api/experiments/{experiment_id}/trace"
                return 202, payload

            cursor = await self._connection.execute(
                """
                SELECT 1 FROM trace_jobs
                WHERE experiment_id <> %s AND state IN ('queued', 'running')
                LIMIT 1
                """,
                (experiment_id,),
            )
            if await cursor.fetchone() is not None:
                raise TraceSlotBusy

            if _expected_candle_count(inputs) > MAX_TRACE_CANDLES:
                payload = _status_payload(experiment_id, inputs, "unavailable")
                payload["reason"] = "trace_limit_exceeded"
                return await self._record_unavailable(
                    experiment_id, job, budget, payload, "trace_limit_exceeded"
                )

            new_record = job is None
            if budget[0] + budget[1] + MAX_ARTIFACT_BYTES > MAX_RETAINED_BYTES:
                raise TraceStorageFull
            if new_record and budget[2] + budget[3] >= MAX_RETAINED_RECORDS:
                raise TraceStorageFull

            if job is None:
                job_id = uuid4()
                await self._connection.execute(
                    """
                    INSERT INTO trace_jobs (
                        id, experiment_id, state, attempts, run_after,
                        reservation_bytes, record_reserved
                    ) VALUES (%s, %s, 'queued', 0, %s, %s, true)
                    """,
                    (job_id, experiment_id, datetime.now(UTC), MAX_ARTIFACT_BYTES),
                )
                await self._connection.execute(
                    """
                    UPDATE trace_storage_budget
                    SET reserved_bytes = reserved_bytes + %s,
                        reserved_records = reserved_records + 1
                    WHERE id = 1
                    """,
                    (MAX_ARTIFACT_BYTES,),
                )
            else:
                job_id = job[0]
                await self._connection.execute(
                    """
                    UPDATE trace_jobs SET generation = generation + 1, state = 'queued',
                        attempts = 0, run_after = %s, lock_owner = NULL,
                        lease_expires_at = NULL, fencing_token = fencing_token + 1,
                        result_status = NULL, reason = NULL, failure_code = NULL,
                        reservation_bytes = %s, completed_at = NULL, started_at = NULL
                    WHERE id = %s
                    """,
                    (datetime.now(UTC), MAX_ARTIFACT_BYTES, job_id),
                )
                await self._connection.execute(
                    """
                    UPDATE trace_storage_budget
                    SET reserved_bytes = reserved_bytes + %s
                    WHERE id = 1
                    """,
                    (MAX_ARTIFACT_BYTES,),
                )

        payload = _status_payload(experiment_id, inputs, "pending")
        payload["job_id"] = str(job_id)
        payload["status_url"] = f"/api/experiments/{experiment_id}/trace"
        return 202, payload

    async def get_page(self, experiment_id: UUID, page_index: int) -> tuple[int, dict[str, object]]:
        inputs = await self._get_inputs(experiment_id)
        status = await self.get_status(experiment_id)
        if status["status"] == "not_requested":
            return 409, status
        if status["status"] != "available":
            return (202 if status["status"] == "pending" else 200), status
        if page_index >= cast(int, status["page_count"]):
            return 404, {"detail": "trace page not found"}

        cursor = await self._connection.execute(
            """
            SELECT symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                   page_count, page_size, id
            FROM trace_artifacts WHERE experiment_id = %s
            """,
            (experiment_id,),
        )
        artifact = await cursor.fetchone()
        if artifact is None:
            raise RuntimeError("available trace manifest is missing")
        symbol, timeframe, start, end, dataset_hash, page_count, page_size, artifact_id = artifact
        cursor = await self._connection.execute(
            """
            SELECT candles FROM trace_candle_pages
            WHERE symbol = %s AND timeframe = %s AND dataset_start = %s
              AND dataset_end = %s AND dataset_hash = %s AND page_index = %s
            """,
            (symbol, timeframe, start, end, dataset_hash, page_index),
        )
        candle_row = await cursor.fetchone()
        cursor = await self._connection.execute(
            "SELECT points FROM trace_point_pages WHERE artifact_id = %s AND page_index = %s",
            (artifact_id, page_index),
        )
        point_row = await cursor.fetchone()
        if candle_row is None or point_row is None:
            raise RuntimeError("published trace page set is incomplete")
        return 200, {
            "id": str(experiment_id),
            "experiment_id": str(experiment_id),
            "status": "available",
            "inputs": _inputs_payload(inputs),
            "dataset_hash": dataset_hash,
            "page_index": page_index,
            "page_count": page_count,
            "page_size": page_size,
            "candles": _wire_candles(cast(list[dict[str, object]], candle_row[0])),
            "points": point_row[0],
        }

    async def _get_inputs(self, experiment_id: UUID) -> ExperimentInput:
        cursor = await self._connection.execute(
            """
            SELECT symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                   strategy_definition_id, strategy_version, combination, fees_bps,
                   slippage_bps, seed, engine_version, code_revision
            FROM experiments
            WHERE id = %s
              AND (%s::text IS NULL OR owner_id = %s OR
                   (%s = 'demo:local-only' AND owner_id = 'legacy:quarantine'))
              AND status = 'completed'
            """,
            (experiment_id, self._owner_id, self._owner_id, self._owner_id),
        )
        row = await cursor.fetchone()
        if row is None:
            raise KeyError("experiment not found")
        combination = row[7]
        return ExperimentInput(
            symbol=row[0],
            timeframe=row[1],
            dataset_start=row[2],
            dataset_end=row[3],
            dataset_hash=row[4],
            strategy_definition_id=row[5],
            strategy_version=row[6],
            parameters=combination["parameters"],
            initial_equity=combination["initial_equity"],
            fees_bps=row[8],
            slippage_bps=row[9],
            seed=row[10],
            engine_version=row[11],
            code_revision=row[12],
        )

    async def _available_status(
        self, experiment_id: UUID, inputs: ExperimentInput
    ) -> dict[str, object]:
        cursor = await self._connection.execute(
            """
            SELECT page_size, page_count, point_count, dataset_hash,
                   dataset_start, dataset_end
            FROM trace_artifacts WHERE experiment_id = %s
            """,
            (experiment_id,),
        )
        artifact = await cursor.fetchone()
        if artifact is None:
            raise RuntimeError("available trace manifest is missing")
        payload = _status_payload(experiment_id, inputs, "available")
        payload.update(
            {
                "page_size": artifact[0],
                "page_count": artifact[1],
                "point_count": artifact[2],
                "dataset_hash": artifact[3],
                "candle_start": artifact[4],
                "candle_end": artifact[5],
            }
        )
        return payload

    async def _record_unavailable(
        self,
        experiment_id: UUID,
        job: tuple[Any, ...] | None,
        budget: tuple[int, ...],
        payload: dict[str, object],
        reason: str,
    ) -> tuple[int, dict[str, object]]:
        status_bytes = _canonical_size(jsonable_encoder(payload))
        old_retained_bytes = 0 if job is None else job[7]
        new_record = job is None
        if budget[0] + budget[1] - old_retained_bytes + status_bytes > MAX_RETAINED_BYTES:
            raise TraceStorageFull
        if new_record and budget[2] + budget[3] >= MAX_RETAINED_RECORDS:
            raise TraceStorageFull
        if job is None:
            await self._connection.execute(
                """
                INSERT INTO trace_jobs (
                    id, experiment_id, state, result_status, reason,
                    retained_bytes, completed_at
                ) VALUES (%s, %s, 'succeeded', 'unavailable', %s, %s, %s)
                """,
                (uuid4(), experiment_id, reason, status_bytes, datetime.now(UTC)),
            )
            await self._connection.execute(
                """
                UPDATE trace_storage_budget
                SET retained_bytes = retained_bytes + %s, retained_records = retained_records + 1
                WHERE id = 1
                """,
                (status_bytes,),
            )
        else:
            await self._connection.execute(
                """
                UPDATE trace_jobs SET generation = generation + 1, state = 'succeeded',
                    result_status = 'unavailable', reason = %s, failure_code = NULL,
                    retained_bytes = %s, reservation_bytes = 0, record_reserved = false,
                    lock_owner = NULL, lease_expires_at = NULL, completed_at = %s
                WHERE id = %s
                """,
                (reason, status_bytes, datetime.now(UTC), job[0]),
            )
            await self._connection.execute(
                """
                UPDATE trace_storage_budget SET
                    reserved_bytes = reserved_bytes - %s,
                    reserved_records = reserved_records - %s,
                    retained_bytes = retained_bytes - %s + %s,
                    retained_records = retained_records + %s
                WHERE id = 1
                """,
                (
                    job[6],
                    int(job[8]),
                    old_retained_bytes,
                    status_bytes,
                    int(job[8]),
                ),
            )
        return 200, payload


def _expected_candle_count(inputs: ExperimentInput) -> int:
    minutes = TIMEFRAME_MINUTES.get(inputs.timeframe)
    if minutes is None or inputs.dataset_end < inputs.dataset_start:
        return 0
    interval = minutes * 60
    duration = (inputs.dataset_end - inputs.dataset_start).total_seconds()
    if duration % interval:
        return 0
    return int(duration // interval) + 1


def _inputs_payload(inputs: ExperimentInput) -> dict[str, object]:
    payload = {field.name: getattr(inputs, field.name) for field in fields(inputs)}
    payload["parameters"] = thaw(inputs.parameters)
    return payload


def _status_payload(experiment_id: UUID, inputs: ExperimentInput, status: str) -> dict[str, object]:
    return {
        "id": str(experiment_id),
        "status": status,
        "inputs": _inputs_payload(inputs),
    }


def _wire_candles(candles: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    numeric_fields = ("open", "high", "low", "close", "volume")
    result: list[dict[str, object]] = []
    for candle in candles:
        wire_candle = dict(candle)
        for field in numeric_fields:
            value = wire_candle[field]
            if isinstance(value, str):
                wire_candle[field] = jsonable_encoder(Decimal(value))
        result.append(wire_candle)
    return result


def _canonical_size(payload: object) -> int:
    return len(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
