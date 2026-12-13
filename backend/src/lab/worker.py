"""Worker process lifecycle and a database-backed health probe."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import socket
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from typing import cast
from uuid import UUID, uuid4


def check_database() -> None:
    """Exit with an error unless the configured database answers SELECT 1."""
    import psycopg

    from lab.config import database_url

    with psycopg.connect(database_url(), connect_timeout=2) as connection:
        connection.execute("SELECT 1")


if __name__ == "__main__" and sys.argv[1:] == ["--check"]:
    check_database()
    raise SystemExit(0)
else:
    import psycopg
    from psycopg import AsyncConnection

    from lab.backtest.trace import TraceUnavailable, TraceUnavailableReason
    from lab.config import database_url
    from lab.observability import configure_logging, correlation_context
    from lab.search.orchestration import SearchOrchestrator
    from lab.search.queue import LEASE_SECONDS, Job, PostgresJobQueue
    from lab.strategy.registry import create_default_registry
    from lab.trace.queue import PostgresTraceQueue, TraceBuildJob
    from lab.trace.worker import execute_trace_build

    logger = logging.getLogger("lab.worker")


async def run() -> None:
    """Poll and execute one bounded durable job at a time."""
    dsn = database_url()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for shutdown_signal in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(shutdown_signal, stop.set)
    worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid4()}"
    logger.info("worker_started", extra={"worker_id": worker_id})
    with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as backtest_executor:
        async with await AsyncConnection.connect(dsn, connect_timeout=2) as connection:
            queue = PostgresJobQueue(connection)
            orchestrator = SearchOrchestrator(
                connection,
                create_default_registry(),
                backtest_executor=backtest_executor,
            )
            while not stop.is_set():
                job = await queue.claim_next(worker_id)
                if job is None:
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=0.25)
                    except TimeoutError:
                        continue
                    break
                heartbeat_stop = asyncio.Event()
                lease_lost = asyncio.Event()
                trace_job = job if isinstance(job, TraceBuildJob) else None
                heartbeat = asyncio.create_task(
                    _heartbeat(
                        dsn,
                        job.id,
                        worker_id,
                        heartbeat_stop,
                        trace_job=trace_job,
                        lease_lost=lease_lost,
                    )
                )
                with correlation_context(job_id=str(job.id)):
                    try:
                        if trace_job is not None:
                            await _handle_trace_job(
                                dsn,
                                connection,
                                trace_job,
                                worker_id=worker_id,
                                stop=stop,
                                lease_lost=lease_lost,
                            )
                        else:
                            assert isinstance(job, Job)
                            if job.job_class == "search_step":
                                await orchestrator.handle_step(job, worker_id=worker_id)
                            else:
                                await orchestrator.handle_candidate(job, worker_id=worker_id)
                    except Exception as error:
                        logger.exception(
                            "job_failed",
                            extra={"job_id": str(job.id), "job_class": job.job_class},
                        )
                        if trace_job is not None:
                            await PostgresTraceQueue(connection).retry(
                                trace_job,
                                worker_id=worker_id,
                                error=type(error).__name__,
                            )
                        else:
                            await queue.retry(
                                job.id,
                                worker_id=worker_id,
                                error=f"{type(error).__name__}: {error}",
                            )
                    finally:
                        heartbeat_stop.set()
                        await heartbeat
    logger.info("worker_stopped", extra={"worker_id": worker_id})


async def _heartbeat(
    dsn: str,
    job_id: UUID,
    worker_id: str,
    stop: asyncio.Event,
    *,
    trace_job: TraceBuildJob | None = None,
    lease_lost: asyncio.Event | None = None,
) -> None:
    interval = LEASE_SECONDS / 3
    try:
        async with await AsyncConnection.connect(dsn, connect_timeout=2) as connection:
            queue = PostgresJobQueue(connection)
            while not stop.is_set():
                try:
                    await asyncio.wait_for(stop.wait(), timeout=interval)
                    return
                except TimeoutError:
                    if trace_job is not None:
                        renewed = await PostgresTraceQueue(connection).renew(
                            trace_job, worker_id=worker_id
                        )
                    else:
                        renewed = await queue.renew(job_id, worker_id=worker_id)
                    if not renewed:
                        if lease_lost is not None:
                            lease_lost.set()
                        return
    except psycopg.Error:
        logger.exception("lease_heartbeat_failed", extra={"job_id": str(job_id)})
        if trace_job is not None and lease_lost is not None:
            lease_lost.set()


async def _handle_trace_job(
    dsn: str,
    connection: AsyncConnection,
    job: TraceBuildJob,
    *,
    worker_id: str,
    stop: asyncio.Event,
    lease_lost: asyncio.Event,
) -> None:
    queue = PostgresTraceQueue(connection)
    outcome, result, deadline_at = await execute_trace_build(
        dsn,
        job,
        worker_id=worker_id,
        stop=stop,
        lease_lost=lease_lost,
    )
    if outcome == "available":
        try:
            published = await queue.publish(
                job,
                worker_id=worker_id,
                manifest=cast(dict[str, object], result),
                deadline_at=deadline_at,
            )
        except TraceUnavailable as error:
            await queue.complete_unavailable(
                job,
                worker_id=worker_id,
                reason=error.reason,
            )
            return
        if not published:
            completed = await queue.complete_failed(
                job,
                worker_id=worker_id,
                failure_code="trace_deadline_exceeded",
            )
            if not completed:
                await queue.discard_attempt(job)
    elif outcome == "unavailable":
        await queue.complete_unavailable(
            job,
            worker_id=worker_id,
            reason=TraceUnavailableReason(str(result)),
        )
    elif outcome == "deadline":
        await queue.complete_failed(
            job,
            worker_id=worker_id,
            failure_code="trace_deadline_exceeded",
        )
    elif outcome == "lease_lost":
        await queue.discard_attempt(job)
    elif outcome == "transient" or outcome == "cancelled":
        await queue.retry(
            job,
            worker_id=worker_id,
            error="trace worker interrupted",
        )


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Crypto Strategy Lab worker")
    parser.add_argument("--check", action="store_true", help="check PostgreSQL connectivity")
    args = parser.parse_args()
    if args.check:
        check_database()
    else:
        asyncio.run(run())


if __name__ == "__main__":
    main()
