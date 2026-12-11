"""Worker process lifecycle and a database-backed health probe."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
from concurrent.futures import ProcessPoolExecutor
from contextlib import suppress
from multiprocessing import get_context

import psycopg

from lab.config import database_url
from lab.observability import configure_logging
from lab.search.execution import execute_job
from lab.search.models import Job
from lab.search.persistence import SearchRepository

logger = logging.getLogger("lab.worker")
_SLOTS = 2


def check_database() -> None:
    """Exit with an error unless the configured database answers SELECT 1."""
    with psycopg.connect(database_url(), connect_timeout=2) as connection:
        connection.execute("SELECT 1")


async def run() -> None:
    database_url()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for shutdown_signal in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(shutdown_signal, stop.set)
    logger.info("worker_started", extra={"job_id": None, "experiment_id": None})
    with ProcessPoolExecutor(max_workers=_SLOTS, mp_context=get_context("spawn")) as pool:
        await dispatch(stop, pool)


async def dispatch(stop: asyncio.Event, pool: ProcessPoolExecutor) -> None:
    active: dict[asyncio.Task[None], Job] = {}
    try:
        while not stop.is_set():
            for task in tuple(active):
                if task.done():
                    active.pop(task)
                    await task
            job = None
            try:
                async with await psycopg.AsyncConnection.connect(
                    database_url(),
                    connect_timeout=2,
                    autocommit=True,
                ) as connection:
                    repository = SearchRepository(connection)
                    for running in active.values():
                        await repository.renew(running)
                    await repository.maintain()
                    kinds = (
                        ("search.run", "backtest.execute")
                        if len(active) < _SLOTS
                        else ("search.run",)
                    )
                    job = await repository.claim(kinds)
            except (psycopg.Error, OSError):
                logger.warning("search_dispatch_unavailable")
            if job is None:
                with suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=0.25)
            elif job.kind == "search.run":
                await execute_job(job, pool)
            else:
                active[asyncio.create_task(execute_job(job, pool))] = job
    finally:
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)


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
