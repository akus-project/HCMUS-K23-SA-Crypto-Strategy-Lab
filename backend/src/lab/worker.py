"""Worker process lifecycle and a database-backed health probe."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import socket
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from uuid import UUID, uuid4

import psycopg
from psycopg import AsyncConnection

from lab.config import database_url
from lab.observability import configure_logging, correlation_context
from lab.search.orchestration import SearchOrchestrator
from lab.search.queue import LEASE_SECONDS, PostgresJobQueue
from lab.strategy.registry import create_default_registry

logger = logging.getLogger("lab.worker")


def check_database() -> None:
    """Exit with an error unless the configured database answers SELECT 1."""
    with psycopg.connect(database_url(), connect_timeout=2) as connection:
        connection.execute("SELECT 1")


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
                heartbeat = asyncio.create_task(_heartbeat(dsn, job.id, worker_id, heartbeat_stop))
                with correlation_context(job_id=str(job.id)):
                    try:
                        if job.job_class == "search_step":
                            await orchestrator.handle_step(job, worker_id=worker_id)
                        else:
                            await orchestrator.handle_candidate(job, worker_id=worker_id)
                    except Exception as error:
                        logger.exception(
                            "job_failed",
                            extra={"job_id": str(job.id), "job_class": job.job_class},
                        )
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
                    if not await queue.renew(job_id, worker_id=worker_id):
                        return
    except psycopg.Error:
        logger.exception("lease_heartbeat_failed", extra={"job_id": str(job_id)})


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
