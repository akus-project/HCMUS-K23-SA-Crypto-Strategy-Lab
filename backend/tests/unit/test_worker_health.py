from __future__ import annotations

import asyncio
from pathlib import Path
from time import monotonic

import pytest

from lab.worker_health import WorkerHealth, probe_worker_health, serve_worker_health


def test_worker_readiness_requires_initialization_and_recent_worker_database_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    monkeypatch.setattr("lab.worker_health.monotonic", lambda: now)
    health = WorkerHealth()
    assert not health.ready()
    health.database_succeeded()
    assert not health.ready()
    health.initialized = True
    assert health.ready()
    now = 120.0
    assert health.ready()
    now = 120.001
    assert not health.ready()
    health.database_succeeded()
    assert health.ready()
    health.database_failed()
    assert not health.ready()


def test_model_failure_marks_worker_unready_until_a_successful_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    monkeypatch.setattr("lab.worker_health.monotonic", lambda: now)
    health = WorkerHealth(initialized=True)
    health.database_succeeded()
    assert health.ready()
    health.model_failed("model_assets_unavailable")
    assert health.model_failure_category == "model_assets_unavailable"
    assert not health.ready()
    health.database_succeeded()
    assert not health.ready()
    health.model_succeeded()
    assert health.model_failure_category is None
    assert health.ready()


def test_worker_busy_cpu_is_not_a_stalled_database_phase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    monkeypatch.setattr("lab.worker_health.monotonic", lambda: now)
    health = WorkerHealth(initialized=True)
    health.begin_database_phase()
    health.database_succeeded()
    now = 121.0
    health.database_succeeded()
    assert not health.ready(), "lease renewal must not hide a stuck dispatch operation"
    health.begin_compute()
    assert health.ready()
    now = 141.0
    health.database_succeeded()
    assert health.ready(), "busy work with fresh lease/database evidence remains operational"
    health.begin_database_phase()
    assert health.ready()
    health.lease_valid = False
    assert not health.ready()
    health.lease_valid = True
    health.draining = True
    assert not health.ready()


@pytest.mark.asyncio
async def test_worker_socket_distinguishes_live_from_ready_and_cleans_up(tmp_path: Path) -> None:
    path = tmp_path / "health.sock"
    health = WorkerHealth()
    async with serve_worker_health(health, path):
        assert await asyncio.to_thread(probe_worker_health, live=True, path=path)
        assert not await asyncio.to_thread(probe_worker_health, path=path)
        health.initialized = True
        health.database_succeeded()
        assert await asyncio.to_thread(probe_worker_health, path=path)
        health.database_failed()
        assert await asyncio.to_thread(probe_worker_health, live=True, path=path)
        assert not await asyncio.to_thread(probe_worker_health, path=path)
        health.database_succeeded()
        health.draining = True
        assert await asyncio.to_thread(probe_worker_health, live=True, path=path)
        assert not await asyncio.to_thread(probe_worker_health, path=path)
    assert not path.exists()
    assert not await asyncio.to_thread(probe_worker_health, live=True, path=path)


@pytest.mark.asyncio
async def test_worker_socket_recovers_from_dead_owner_without_replacing_live_owner(
    tmp_path: Path,
) -> None:
    path = tmp_path / "health.sock"
    abandoned = await asyncio.start_unix_server(lambda _reader, _writer: None, path=path)
    abandoned.close()
    await abandoned.wait_closed()
    assert path.exists()

    health = WorkerHealth()
    async with serve_worker_health(health, path):
        assert await asyncio.to_thread(probe_worker_health, live=True, path=path)
        with pytest.raises(OSError):
            async with serve_worker_health(WorkerHealth(), path):
                pytest.fail("another worker must not replace a live probe")
        assert await asyncio.to_thread(probe_worker_health, live=True, path=path)
    assert not path.exists()


@pytest.mark.asyncio
async def test_unresponsive_socket_cannot_report_a_live_worker(tmp_path: Path) -> None:
    path = tmp_path / "stalled.sock"

    async def stalled(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await reader.read(1)
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_unix_server(stalled, path=path)
    async with server:
        started = monotonic()
        assert not await asyncio.to_thread(probe_worker_health, live=True, path=path)
        assert monotonic() - started < 3
