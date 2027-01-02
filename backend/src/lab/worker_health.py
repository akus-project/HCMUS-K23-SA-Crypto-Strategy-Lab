"""Local health evidence owned by the running worker event loop."""

from __future__ import annotations

import os
import socket
import stat
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncio

SOCKET_PATH = Path("/tmp/crypto-strategy-lab-worker.sock")
PROBE_TIMEOUT_SECONDS = 2
FRESHNESS_SECONDS = 20


@dataclass
class WorkerHealth:
    initialized: bool = False
    draining: bool = False
    lease_valid: bool = True
    database_ok: bool = False
    last_database_success: float | None = None
    database_phase_started: float | None = None
    model_ok: bool = True
    model_failure_category: str | None = None

    def database_succeeded(self) -> None:
        self.database_ok = True
        self.last_database_success = monotonic()

    def database_failed(self) -> None:
        self.database_ok = False

    def model_succeeded(self) -> None:
        self.model_ok = True
        self.model_failure_category = None

    def model_failed(self, category: str) -> None:
        self.model_ok = False
        self.model_failure_category = category

    def begin_database_phase(self) -> None:
        self.database_phase_started = monotonic()

    def begin_compute(self) -> None:
        self.database_phase_started = None

    def ready(self) -> bool:
        now = monotonic()
        return (
            self.initialized
            and not self.draining
            and self.lease_valid
            and self.database_ok
            and self.model_ok
            and self.last_database_success is not None
            and now - self.last_database_success <= FRESHNESS_SECONDS
            and (
                self.database_phase_started is None
                or now - self.database_phase_started <= FRESHNESS_SECONDS
            )
        )


@asynccontextmanager
async def serve_worker_health(
    health: WorkerHealth, path: Path = SOCKET_PATH
) -> AsyncIterator[None]:
    import asyncio

    if not hasattr(asyncio, "start_unix_server"):
        yield
        return

    async def respond(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            writer.write(b"ready\n" if health.ready() else b"not_ready\n")
            await writer.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()

    if path.exists():
        existing = path.lstat()
        if not stat.S_ISSOCK(existing.st_mode):
            raise FileExistsError(path)
        try:
            _reader, writer = await asyncio.wait_for(
                asyncio.open_unix_connection(path), PROBE_TIMEOUT_SECONDS
            )
        except (ConnectionRefusedError, FileNotFoundError):
            if path.exists() and path.lstat().st_ino == existing.st_ino:
                path.unlink()
        else:
            writer.close()
            await writer.wait_closed()
            raise FileExistsError(f"worker already owns {path}")

    server = await asyncio.start_unix_server(respond, path=path, limit=32)
    os.chmod(path, 0o600)
    inode = path.stat().st_ino
    try:
        async with server:
            yield
    finally:
        server.close()
        await server.wait_closed()
        if path.exists() and path.stat().st_ino == inode:
            path.unlink()


def probe_worker_health(*, live: bool = False, path: Path = SOCKET_PATH) -> bool:
    if not hasattr(socket, "AF_UNIX"):
        return False
    deadline = monotonic() + PROBE_TIMEOUT_SECONDS
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(PROBE_TIMEOUT_SECONDS)
            client.connect(str(path))
            response = b""
            while b"\n" not in response and len(response) < 32:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    return False
                client.settimeout(remaining)
                chunk = client.recv(32 - len(response))
                if not chunk:
                    break
                response += chunk
        return response == b"ready\n" or (live and response == b"not_ready\n")
    except OSError:
        return False
