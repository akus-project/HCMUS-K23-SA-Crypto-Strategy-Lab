"""Killable process execution and attempt-scoped trace page staging."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from multiprocessing import get_context
from multiprocessing.connection import Connection
from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
from fastapi.encoders import jsonable_encoder

from lab.backtest.experiments import ExperimentInput
from lab.backtest.trace import (
    HistoricalTrace,
    TraceUnavailable,
    TraceUnavailableReason,
    trace_experiment,
)
from lab.market.models import Candle
from lab.market.persistence import CandleRepository
from lab.observability import configure_logging, correlation_context
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.registry import create_default_registry
from lab.trace.persistence import (
    MAX_ARTIFACT_BYTES,
    MAX_PAGE_BYTES,
    PAGE_SIZE,
    PostgresTraceRepository,
    _canonical_size,
    _expected_candle_count,
    _inputs_payload,
)
from lab.trace.queue import PostgresTraceQueue, TraceBuildJob, TraceLeaseLost, _page_size

TRACE_DEADLINE_SECONDS = 60
TRACE_CLEANUP_GRACE_SECONDS = 2
TracePhase = Literal["database", "compute"]
logger = logging.getLogger("lab.trace.worker")


async def execute_trace_build(
    dsn: str,
    job: TraceBuildJob,
    *,
    worker_id: str,
    stop: asyncio.Event,
    lease_lost: asyncio.Event,
    on_phase: Callable[[TracePhase], None] | None = None,
) -> tuple[str, object | None, datetime]:
    context = get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(
        target=_trace_child_entry,
        args=(dsn, job, worker_id, child),
        daemon=False,
    )
    process.start()
    child.close()
    deadline_at = datetime.now(UTC) + timedelta(seconds=TRACE_DEADLINE_SECONDS)
    deadline = time.monotonic() + TRACE_DEADLINE_SECONDS
    try:
        child_result: list[tuple[str, object | None]] = []
        outcome = await _supervise_trace_process(
            process,
            stop=stop,
            lease_lost=lease_lost,
            deadline=deadline,
            cleanup_grace_seconds=TRACE_CLEANUP_GRACE_SECONDS,
            phase_pipe=parent,
            on_phase=on_phase,
            child_result=child_result,
        )
        if outcome != "completed":
            return outcome, None, deadline_at
        if child_result:
            result = child_result[0]
            return str(result[0]), result[1], deadline_at
        return "transient", None, deadline_at
    finally:
        parent.close()
        child.close()
        if process.is_alive():
            await _terminate_and_reap(process, TRACE_CLEANUP_GRACE_SECONDS)
        else:
            process.join()


async def _supervise_trace_process(
    process: Any,
    *,
    stop: asyncio.Event,
    lease_lost: asyncio.Event,
    deadline: float,
    cleanup_grace_seconds: float,
    phase_pipe: Connection | None = None,
    on_phase: Callable[[TracePhase], None] | None = None,
    child_result: list[tuple[str, object | None]] | None = None,
) -> Literal["completed", "cancelled", "lease_lost", "deadline"]:
    while process.is_alive():
        if phase_pipe is not None:
            _receive_trace_messages(phase_pipe, on_phase, child_result)
        outcome: Literal["cancelled", "lease_lost", "deadline"] | None = (
            "cancelled"
            if stop.is_set()
            else "lease_lost"
            if lease_lost.is_set()
            else "deadline"
            if time.monotonic() >= deadline
            else None
        )
        if outcome is not None:
            await _terminate_and_reap(process, cleanup_grace_seconds)
            return outcome
        await asyncio.sleep(0.05)
    process.join()
    if phase_pipe is not None:
        _receive_trace_messages(phase_pipe, on_phase, child_result)
    return "completed"


def _receive_trace_messages(
    pipe: Connection,
    on_phase: Callable[[TracePhase], None] | None,
    child_result: list[tuple[str, object | None]] | None,
) -> None:
    while True:
        try:
            if not pipe.poll():
                return
            message = pipe.recv()
        except (EOFError, BrokenPipeError):
            return
        if (
            isinstance(message, tuple)
            and len(message) == 2
            and message[0] == "phase"
            and message[1] in ("database", "compute")
        ):
            if on_phase is not None:
                on_phase(message[1])
        elif child_result is not None:
            child_result.append(message)


async def _terminate_and_reap(process: Any, grace_seconds: float) -> None:
    if process.is_alive():
        _signal_child(process, force=False)
        grace_deadline = time.monotonic() + grace_seconds
        while process.is_alive() and time.monotonic() < grace_deadline:
            await asyncio.sleep(0.05)
        if process.is_alive():
            _signal_child(process, force=True)
    while process.is_alive():
        await asyncio.sleep(0.05)
    process.join()


def _signal_child(process: Any, *, force: bool) -> None:
    if os.name == "posix" and process.pid is not None:
        signum = signal.SIGKILL if force else signal.SIGTERM
        try:
            os.killpg(process.pid, signum)
            return
        except ProcessLookupError:
            pass
    if force and hasattr(process, "kill"):
        process.kill()
    else:
        process.terminate()


def _trace_child_entry(
    dsn: str,
    job: TraceBuildJob,
    worker_id: str,
    result_pipe: Connection,
) -> None:
    if os.name == "posix":
        os.setsid()

    def report_phase(phase: TracePhase) -> None:
        result_pipe.send(("phase", phase))

    configure_logging()
    with correlation_context(job_id=str(job.id), experiment_id=str(job.experiment_id)):
        try:
            if os.name == "nt":
                manifest = asyncio.run(
                    _replay_and_stage(dsn, job, worker_id, report_phase),
                    loop_factory=asyncio.SelectorEventLoop,
                )
            else:
                manifest = asyncio.run(_replay_and_stage(dsn, job, worker_id, report_phase))
        except TraceUnavailable as error:
            result_pipe.send(("unavailable", error.reason.value))
        except TraceLeaseLost:
            result_pipe.send(("lease_lost", None))
        except (psycopg.Error, OSError, TimeoutError):
            result_pipe.send(("transient", None))
        except Exception:
            logger.exception(
                "trace_child_failed",
                extra={"worker_id": worker_id, "job_class": job.job_class},
            )
            result_pipe.send(("transient", None))
        else:
            result_pipe.send(("available", manifest))
        finally:
            result_pipe.close()


async def _replay_and_stage(
    dsn: str,
    job: TraceBuildJob,
    worker_id: str,
    report_phase: Callable[[TracePhase], None],
) -> dict[str, object]:
    report_phase("database")
    async with await psycopg.AsyncConnection.connect(
        dsn, autocommit=True, connect_timeout=2
    ) as connection:
        row = await (
            await connection.execute(
                "SELECT owner_id FROM experiments WHERE id = %s",
                (job.experiment_id,),
            )
        ).fetchone()
        if row is None:
            raise KeyError("experiment not found")
        owner_id = str(row[0])
        repository = PostgresTraceRepository(connection, owner_id=owner_id)
        inputs = await repository._get_inputs(job.experiment_id)
        candles = await asyncio.to_thread(_load_history, dsn, inputs)
        historical = await trace_experiment(
            inputs,
            candles,
            StrategyDefinitionRepository(connection, owner_id=owner_id),
            create_default_registry(),
            on_phase=report_phase,
        )
        report_phase("compute")
        page_data, manifest = _serialize_trace(job.experiment_id, inputs, candles, historical)
        trace_queue = PostgresTraceQueue(connection)
        report_phase("database")
        for page in page_data:
            await trace_queue.stage_page(
                job,
                worker_id=worker_id,
                page_index=page["page_index"],
                page_count=len(page_data),
                symbol=inputs.symbol,
                timeframe=inputs.timeframe,
                dataset_start=inputs.dataset_start,
                dataset_end=inputs.dataset_end,
                dataset_hash=inputs.dataset_hash,
                candles=page["candles"],
                points=page["points"],
                candle_payload_bytes=page["candle_payload_bytes"],
                point_payload_bytes=page["point_payload_bytes"],
            )
        return manifest


def _load_history(dsn: str, inputs: ExperimentInput) -> list[Candle]:
    with psycopg.connect(dsn, connect_timeout=2) as connection:
        return CandleRepository(connection).history(
            inputs.symbol,
            inputs.timeframe,
            inputs.dataset_start,
            inputs.dataset_end,
        )


def _serialize_trace(
    experiment_id: UUID,
    inputs: ExperimentInput,
    candles: list[Candle],
    trace: HistoricalTrace,
) -> tuple[list[dict[str, Any]], dict[str, object]]:
    if not candles:
        raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)
    page_count = (len(candles) + PAGE_SIZE - 1) // PAGE_SIZE
    inputs_data = jsonable_encoder(_inputs_payload(inputs))
    serialized_candles = [jsonable_encoder(asdict(candle)) for candle in candles]
    for candle, payload in zip(candles, serialized_candles, strict=True):
        for field in ("open", "high", "low", "close", "volume"):
            value = getattr(candle, field)
            payload[field] = str(value) if value is not None else None
    points_by_page: list[list[dict[str, object]]] = [[] for _ in range(page_count)]
    candle_indexes = {candle.open_time: index for index, candle in enumerate(candles)}
    for point in trace.points:
        candle_index = candle_indexes.get(point.candle_open_time)
        if candle_index is None:
            raise TraceUnavailable(TraceUnavailableReason.INCOMPLETE_HISTORY)
        points_by_page[candle_index // PAGE_SIZE].append(
            {
                "candle_open_time": point.candle_open_time,
                "signal_close_time": point.signal_close_time,
                "next_open_time": point.next_open_time,
                "signal": point.signal.value,
                "indicators": dict(point.indicators),
                "position": point.position,
            }
        )
    artifact_id = uuid4()
    manifest: dict[str, object] = jsonable_encoder(
        {
            "artifact_id": str(artifact_id),
            "experiment_id": str(experiment_id),
            "inputs": inputs_data,
            "symbol": inputs.symbol,
            "timeframe": inputs.timeframe,
            "dataset_start": inputs.dataset_start,
            "dataset_end": inputs.dataset_end,
            "dataset_hash": inputs.dataset_hash,
            "page_size": PAGE_SIZE,
            "page_count": page_count,
            "point_count": len(trace.points),
        }
    )
    pages: list[dict[str, Any]] = []
    manifest_without_artifact_id = dict(manifest)
    manifest_without_artifact_id.pop("artifact_id")
    status_payload = jsonable_encoder(
        {
            "id": str(experiment_id),
            "status": "available",
            "inputs": inputs_data,
            "page_size": PAGE_SIZE,
            "page_count": page_count,
            "point_count": len(trace.points),
            "dataset_hash": inputs.dataset_hash,
            "candle_start": inputs.dataset_start,
            "candle_end": inputs.dataset_end,
        }
    )
    artifact_bytes = _canonical_size(manifest_without_artifact_id) + _canonical_size(status_payload)
    for page_index in range(page_count):
        start = page_index * PAGE_SIZE
        page_candles = serialized_candles[start : start + PAGE_SIZE]
        page_points = jsonable_encoder(points_by_page[page_index])
        page_size = _page_size(
            experiment_id,
            inputs_payload=inputs_data,
            dataset_hash=inputs.dataset_hash,
            page_index=page_index,
            page_count=page_count,
            candles=page_candles,
            points=page_points,
        )
        if page_size > MAX_PAGE_BYTES:
            raise TraceUnavailable(TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE)
        candle_bytes = _canonical_size(page_candles)
        point_bytes = _canonical_size(page_points)
        artifact_bytes += page_size
        pages.append(
            {
                "page_index": page_index,
                "candles": page_candles,
                "points": page_points,
                "candle_payload_bytes": candle_bytes,
                "point_payload_bytes": point_bytes,
            }
        )
    if artifact_bytes > MAX_ARTIFACT_BYTES or len(candles) != _expected_candle_count(inputs):
        reason = (
            TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE
            if artifact_bytes > MAX_ARTIFACT_BYTES
            else TraceUnavailableReason.INCOMPLETE_HISTORY
        )
        raise TraceUnavailable(reason)
    return pages, manifest
