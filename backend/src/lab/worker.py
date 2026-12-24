"""Worker process lifecycle and worker-owned liveness/readiness probes."""

from __future__ import annotations

import sys

if __name__ == "__main__" and sys.argv[1:] in (["--check"], ["--check-live"]):
    from lab.worker_health import probe_worker_health

    raise SystemExit(0 if probe_worker_health(live=sys.argv[1] == "--check-live") else 1)
else:
    import argparse
    import asyncio
    import logging
    import os
    import signal
    import socket
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    from typing import cast
    from uuid import UUID, uuid4

    import psycopg
    from psycopg import AsyncConnection

    from lab.backtest.trace import TraceUnavailable, TraceUnavailableReason
    from lab.config import database_url, gemini_api_key
    from lab.news import (
        GeminiSentimentAnalyzer,
        NewsCollectionService,
        NewsRepository,
        SentimentRepository,
        SentimentService,
        create_default_news_providers,
    )
    from lab.observability import configure_logging, correlation_context
    from lab.search.orchestration import SearchOrchestrator
    from lab.search.queue import LEASE_SECONDS, Job, PostgresJobQueue
    from lab.strategy.registry import create_default_registry
    from lab.trace.queue import PostgresTraceQueue, TraceBuildJob
    from lab.trace.worker import execute_trace_build
    from lab.worker_health import WorkerHealth, probe_worker_health, serve_worker_health

    logger = logging.getLogger("lab.worker")


async def run() -> None:
    """Poll and execute one bounded durable job at a time."""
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
    logger.info("worker_started", extra={"worker_id": worker_id})
    async with (
        serve_worker_health(health),
        await AsyncConnection.connect(dsn, connect_timeout=2) as connection,
    ):
        with ProcessPoolExecutor(
            max_workers=1, mp_context=get_context("spawn")
        ) as backtest_executor:
            queue = PostgresJobQueue(connection)
            orchestrator = SearchOrchestrator(
                connection,
                create_default_registry(),
                backtest_executor=backtest_executor,
                health=health,
            )
            news_collector = (
                asyncio.create_task(_news_collector_loop(dsn, stop))
                if _news_collector_enabled()
                else None
            )
            try:
                while not stop.is_set():
                    health.begin_database_phase()
                    claim_task = asyncio.create_task(queue.claim_next(worker_id))
                    stop_task = asyncio.create_task(stop.wait())
                    done, _pending = await asyncio.wait(
                        (claim_task, stop_task),
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if claim_task in done:
                        stop_task.cancel()
                        await asyncio.gather(stop_task, return_exceptions=True)
                        job = claim_task.result()
                    else:
                        claim_task.cancel()
                        try:
                            job = await claim_task
                        except asyncio.CancelledError:
                            job = None
                    health.database_succeeded()
                    health.initialized = True
                    health.lease_valid = True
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
                            job_class=job.job_class,
                            run_id=job.run_id if isinstance(job, Job) else None,
                            trace_job=trace_job,
                            lease_lost=lease_lost,
                            health=health,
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
                                    health=health,
                                )
                            else:
                                assert isinstance(job, Job)
                                if job.job_class == "search_step":
                                    await orchestrator.handle_step(job, worker_id=worker_id)
                                else:
                                    await orchestrator.handle_candidate(job, worker_id=worker_id)
                            health.database_succeeded()
                        except Exception as error:
                            if isinstance(error, psycopg.Error):
                                health.database_failed()
                            logger.exception(
                                "job_failed",
                                extra={
                                    "job_id": str(job.id),
                                    "job_class": job.job_class,
                                    "worker_id": worker_id,
                                    **({"run_id": str(job.run_id)} if isinstance(job, Job) else {}),
                                },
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
            finally:
                if news_collector is not None:
                    if not news_collector.done():
                        news_collector.cancel()
                    await asyncio.gather(news_collector, return_exceptions=True)
    logger.info("worker_stopped", extra={"worker_id": worker_id})


def _news_collector_enabled() -> bool:
    raw = os.environ.get("NEWS_COLLECTOR_ENABLED", "").strip().lower()
    if raw in ("0", "false", "no"):
        return False
    if raw in ("1", "true", "yes"):
        return True
    return gemini_api_key() is not None


async def _news_collector_loop(
    dsn: str,
    stop: asyncio.Event,
    *,
    interval_seconds: float = 300.0,
) -> None:
    """Periodically collect RSS news into PostgreSQL without blocking job execution."""
    providers = create_default_news_providers()
    while not stop.is_set():
        try:
            async with await AsyncConnection.connect(
                dsn, connect_timeout=2, autocommit=True
            ) as news_connection:
                service = NewsCollectionService(
                    providers=providers,
                    store=NewsRepository(news_connection),
                )
                results = await service.collect_once()
                logger.info(
                    "news_collection_completed",
                    extra={
                        "providers": [
                            {
                                "provider": item.provider,
                                "fetched": item.fetched,
                                "stored": item.stored,
                                "error": item.error,
                            }
                            for item in results
                        ]
                    },
                )
                api_key = gemini_api_key()
                if api_key is not None:
                    sentiment_result = await SentimentService(
                        analyzer=GeminiSentimentAnalyzer(api_key=api_key),
                        store=SentimentRepository(news_connection),
                    ).classify_pending(limit=25)
                    logger.info(
                        "news_sentiment_completed",
                        extra={
                            "attempted": sentiment_result.attempted,
                            "classified": sentiment_result.classified,
                            "failed": sentiment_result.failed,
                        },
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("news_collection_failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
            return
        except TimeoutError:
            continue


async def _heartbeat(
    dsn: str,
    job_id: UUID,
    worker_id: str,
    stop: asyncio.Event,
    *,
    job_class: str,
    run_id: UUID | None = None,
    trace_job: TraceBuildJob | None = None,
    lease_lost: asyncio.Event | None = None,
    health: WorkerHealth | None = None,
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
                        if health is not None:
                            health.lease_valid = False
                        if lease_lost is not None:
                            lease_lost.set()
                        return
                    if health is not None:
                        health.database_succeeded()
    except psycopg.Error:
        if health is not None:
            health.database_failed()
        extra = {"job_id": str(job_id), "worker_id": worker_id, "job_class": job_class}
        if run_id is not None:
            extra["run_id"] = str(run_id)
        logger.exception("lease_heartbeat_failed", extra=extra)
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
    health: WorkerHealth | None = None,
) -> None:
    queue = PostgresTraceQueue(connection)

    def report_phase(phase: str) -> None:
        if health is None:
            return
        if phase == "compute":
            health.begin_compute()
        elif phase == "database":
            health.begin_database_phase()

    try:
        outcome, result, deadline_at = await execute_trace_build(
            dsn,
            job,
            worker_id=worker_id,
            stop=stop,
            lease_lost=lease_lost,
            on_phase=report_phase,
        )
    finally:
        if health is not None:
            health.begin_database_phase()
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
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--check", action="store_true", help="probe running worker readiness")
    checks.add_argument(
        "--check-live", action="store_true", help="probe worker event-loop liveness"
    )
    args = parser.parse_args()
    if args.check or args.check_live:
        raise SystemExit(0 if probe_worker_health(live=args.check_live) else 1)
    elif sys.platform == "win32":
        asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(run())


if __name__ == "__main__":
    main()
