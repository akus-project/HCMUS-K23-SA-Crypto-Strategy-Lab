"""Independent, bounded PostgreSQL shadow projector process."""

from __future__ import annotations

import asyncio
import logging
import signal

from psycopg import AsyncConnection

from lab.config import database_url
from lab.leaderboard.shadow import ShadowProjector
from lab.observability import configure_logging

logger = logging.getLogger("lab.leaderboard.shadow")


async def run() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for shutdown_signal in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(shutdown_signal, stop.set)
    while not stop.is_set():
        try:
            async with await AsyncConnection.connect(
                database_url(),
                connect_timeout=2,
                autocommit=True,
                options="-c statement_timeout=10000",
            ) as connection:
                projector = ShadowProjector(connection)
                while not stop.is_set():
                    if await projector.project_once():
                        continue
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=0.25)
                    except TimeoutError:
                        pass
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("shadow_projection_unavailable")
            try:
                await asyncio.wait_for(stop.wait(), timeout=1)
            except TimeoutError:
                pass


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run())
