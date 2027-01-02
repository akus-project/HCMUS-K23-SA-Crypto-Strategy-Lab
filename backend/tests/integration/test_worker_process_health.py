"""Worker process probe regressions against the real PostgreSQL fixture."""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import AsyncConnection

from lab.search.queue import PostgresJobQueue
from lab.worker_health import probe_worker_health

APPLICATION_NAME = "worker-health-regression"


def worker_environment(**extra: str) -> dict[str, str]:
    return {
        **os.environ,
        "DATABASE_URL": os.environ.get("SEARCH_DATABASE_URL", os.environ["DATABASE_URL"]),
        "LAB_WORKLOAD_ROLE": "search",
        **extra,
    }


def wait_for_probe(expected: bool, *, timeout: float = 20) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if probe_worker_health() == expected:
            return
        time.sleep(0.05)
    pytest.fail(f"worker readiness did not become {expected} within {timeout}s")


@pytest.fixture
def worker_process(tmp_path: Path) -> Iterator[subprocess.Popen[str]]:
    environment = worker_environment(PGAPPNAME=APPLICATION_NAME)
    log_path = tmp_path / "worker.log"
    with log_path.open("w") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "lab.worker"],
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            try:
                wait_for_probe(True)
            except pytest.fail.Exception as error:
                log.flush()
                raise AssertionError(log_path.read_text()) from error
            assert process.poll() is None
            yield process
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGCONT)
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def test_database_access_does_not_prove_a_missing_worker_is_ready() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "lab.worker", "--check"],
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert result.returncode != 0, "a reachable database cannot substitute for a running worker"


@pytest.mark.parametrize("flag", ["--check", "--check-live"])
def test_missing_worker_probe_does_not_need_database_configuration(flag: str) -> None:
    environment = os.environ.copy()
    environment.pop("DATABASE_URL", None)
    result = subprocess.run(
        [sys.executable, "-m", "lab.worker", flag],
        env=environment,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == 1
    assert "Traceback" not in result.stderr


def test_stopped_worker_fails_both_probes_and_recovers(
    worker_process: subprocess.Popen[str],
) -> None:
    assert probe_worker_health(live=True)
    worker_process.send_signal(signal.SIGSTOP)
    try:
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            assert connection.execute("SELECT 1").fetchone() == (1,)
        assert not probe_worker_health(live=True)
        assert not probe_worker_health()
    finally:
        worker_process.send_signal(signal.SIGCONT)
    wait_for_probe(True)
    assert probe_worker_health(live=True)


def test_stalled_dispatch_is_not_ready_while_worker_remains_live(
    worker_process: subprocess.Popen[str],
) -> None:
    with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as blocker:
        blocker.execute("LOCK TABLE jobs IN ACCESS EXCLUSIVE MODE")
        wait_for_probe(False, timeout=24)
        assert worker_process.poll() is None
        assert probe_worker_health(live=True)
    wait_for_probe(True)


def test_worker_database_connection_loss_cannot_report_ready(
    worker_process: subprocess.Popen[str],
) -> None:
    with psycopg.connect(
        os.environ.get("SEARCH_DATABASE_URL", os.environ["DATABASE_URL"])
    ) as connection:
        rows = connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE application_name = %s AND pid <> pg_backend_pid()",
            (APPLICATION_NAME,),
        ).fetchall()
        assert rows and all(row[0] for row in rows)
    wait_for_probe(False)


def test_idle_worker_shutdown_removes_probe_socket(
    worker_process: subprocess.Popen[str],
) -> None:
    worker_process.terminate()
    assert worker_process.wait(timeout=8) == 0
    assert not probe_worker_health(live=True)
    assert not probe_worker_health()
    assert not Path("/tmp/crypto-strategy-lab-worker.sock").exists()


def test_worker_restart_after_crash_recovers_its_probe(
    worker_process: subprocess.Popen[str], tmp_path: Path
) -> None:
    worker_process.kill()
    worker_process.wait(timeout=5)
    assert Path("/tmp/crypto-strategy-lab-worker.sock").exists()
    assert not probe_worker_health(live=True)

    with (tmp_path / "restarted-worker.log").open("w") as log:
        restarted = subprocess.Popen(
            [sys.executable, "-m", "lab.worker"],
            env=worker_environment(),
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            wait_for_probe(True)
            assert restarted.poll() is None
        finally:
            if restarted.poll() is None:
                restarted.terminate()
                restarted.wait(timeout=8)
    assert not probe_worker_health(live=True)


@pytest.mark.asyncio
async def test_shutdown_cancels_blocked_queue_claim_before_it_starts_a_job(
    tmp_path: Path,
) -> None:
    run_id = uuid4()
    application_name = f"shutdown-claim-{run_id}"
    log_path = tmp_path / "shutdown-claim-worker.log"
    async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
        queue = PostgresJobQueue(connection)
        await queue.create_run(run_id=run_id, seed=17, inputs={}, limits={"max_candidates": 1})
        job_id = await queue.enqueue(run_id, "search_step", {})

    process: subprocess.Popen[str] | None = None
    try:
        environment = worker_environment(PGAPPNAME=application_name)
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as blocker:
            blocker.execute("SELECT id FROM queue_dispatch_state WHERE id = 1 FOR UPDATE")
            with log_path.open("w") as log:
                process = subprocess.Popen(
                    [sys.executable, "-m", "lab.worker"],
                    env=environment,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                deadline = time.monotonic() + 10
                blocking_pids: list[int] = []
                while time.monotonic() < deadline:
                    with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as observer:
                        worker_pid = observer.execute(
                            "SELECT pid FROM pg_stat_activity WHERE application_name = %s",
                            (application_name,),
                        ).fetchone()
                        if worker_pid is not None:
                            blocking_pids = observer.execute(
                                "SELECT unnest(pg_blocking_pids(%s))", worker_pid
                            ).fetchall()
                    if blocking_pids:
                        break
                    if process.poll() is not None:
                        break
                    await asyncio.sleep(0.05)
                assert blocking_pids, (
                    "worker never blocked while claiming a job; "
                    f"process={process.poll()}, blocking_pids={blocking_pids}, "
                    f"log={log_path.read_text()}"
                )

                process.send_signal(signal.SIGTERM)
                try:
                    await asyncio.to_thread(process.wait, timeout=5)
                except subprocess.TimeoutExpired as error:
                    process.kill()
                    await asyncio.to_thread(process.wait, timeout=5)
                    raise AssertionError(
                        "worker did not cancel the blocked claim and stop while PostgreSQL "
                        "still held the dispatch lock"
                    ) from error

                assert process.returncode == 0
                async with await AsyncConnection.connect(
                    os.environ["MIGRATION_DATABASE_URL"]
                ) as connection:
                    cursor = await connection.execute(
                        "SELECT state, attempts, lock_owner FROM jobs WHERE id = %s", (job_id,)
                    )
                    assert await cursor.fetchone() == ("queued", 0, None)
            blocker.rollback()
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            await asyncio.to_thread(process.wait, timeout=5)
        async with await AsyncConnection.connect(
            os.environ["MIGRATION_DATABASE_URL"]
        ) as connection:
            await connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
