"""Separately restartable bounded model-classification worker process."""

from __future__ import annotations

import sys
from pathlib import Path

MODEL_WORKER_SOCKET_PATH = Path("/tmp/crypto-strategy-lab-model-worker.sock")

if __name__ == "__main__" and sys.argv[1:] in (["--check"], ["--check-live"]):
    from lab.worker_health import probe_worker_health

    raise SystemExit(
        0
        if probe_worker_health(
            live=sys.argv[1] == "--check-live",
            path=MODEL_WORKER_SOCKET_PATH,
        )
        else 1
    )
else:
    import argparse
    import asyncio
    import logging
    import os
    import signal
    import socket
    from uuid import uuid4

    import psycopg
    from psycopg import AsyncConnection

    from lab.config import database_url
    from lab.news.analyzer import FinBertSentimentAnalyzer
    from lab.news.classification import (
        CLASSIFICATION_BATCH_LIMIT,
        ModelClassificationWorker,
        PostgresClassificationJobQueue,
    )
    from lab.observability import configure_logging
    from lab.worker_health import WorkerHealth, probe_worker_health, serve_worker_health

    logger = logging.getLogger("lab.model_worker")

    async def run() -> None:
        """Claim and classify one bounded batch at a time until stopped."""
        dsn = database_url()
        stop = asyncio.Event()
        health = WorkerHealth()
        loop = asyncio.get_running_loop()

        def request_stop() -> None:
            health.draining = True
            stop.set()

        for shutdown_signal in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(shutdown_signal, request_stop)
            except NotImplementedError:
                signal.signal(
                    shutdown_signal,
                    lambda _signum, _frame: loop.call_soon_threadsafe(request_stop),
                )
        worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid4()}"
        analyzer = FinBertSentimentAnalyzer(local_files_only=True)
        logger.info(
            "model_worker_started",
            extra={"worker_id": worker_id, "model_version": analyzer.model_version},
        )
        async with (
            serve_worker_health(health, MODEL_WORKER_SOCKET_PATH),
            await AsyncConnection.connect(dsn, connect_timeout=2) as connection,
        ):
            queue = PostgresClassificationJobQueue(connection)
            worker = ModelClassificationWorker(
                queue=queue,
                analyzer=analyzer,
                worker_id=worker_id,
                batch_limit=CLASSIFICATION_BATCH_LIMIT,
                health=health,
            )
            try:
                while not stop.is_set():
                    health.begin_database_phase()
                    try:
                        result = await worker.run_cycle()
                    except psycopg.Error:
                        health.database_failed()
                        logger.exception(
                            "model_worker_database_failed", extra={"worker_id": worker_id}
                        )
                        await _wait_for_stop(stop, 0.5)
                        continue
                    health.database_succeeded()
                    health.initialized = True
                    logger.info(
                        "model_classification_cycle",
                        extra={"worker_id": worker_id, **result.as_dict()},
                    )
                    if result.attempted == 0 and result.enqueued == 0:
                        await _wait_for_stop(stop, 0.25)
            finally:
                logger.info("model_worker_stopped", extra={"worker_id": worker_id})

    async def _wait_for_stop(stop: asyncio.Event, timeout: float) -> None:
        try:
            await asyncio.wait_for(stop.wait(), timeout=timeout)
        except TimeoutError:
            return

    def main() -> int:
        configure_logging()
        parser = argparse.ArgumentParser(description="Crypto Strategy Lab model worker")
        checks = parser.add_mutually_exclusive_group()
        checks.add_argument("--check", action="store_true", help="probe model worker readiness")
        checks.add_argument(
            "--check-live", action="store_true", help="probe model worker event-loop liveness"
        )
        args = parser.parse_args()
        if args.check or args.check_live:
            return (
                0 if probe_worker_health(live=args.check_live, path=MODEL_WORKER_SOCKET_PATH) else 1
            )
        if sys.platform == "win32":
            asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
        else:
            asyncio.run(run())
        return 0

    if __name__ == "__main__":
        raise SystemExit(main())
