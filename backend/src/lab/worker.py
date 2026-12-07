"""Worker process lifecycle and a database-backed health probe."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal

import psycopg

from lab.config import database_url
from lab.observability import configure_logging

logger = logging.getLogger("lab.worker")


def check_database() -> None:
    """Exit with an error unless the configured database answers SELECT 1."""
    with psycopg.connect(database_url(), connect_timeout=2) as connection:
        connection.execute("SELECT 1")


async def run() -> None:
    """Keep the worker role alive until shutdown handling is implemented."""
    database_url()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for shutdown_signal in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(shutdown_signal, stop.set)
    logger.info("worker_started", extra={"job_id": None, "experiment_id": None})
    await stop.wait()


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
