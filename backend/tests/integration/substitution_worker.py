"""Bounded child process driving the real queue and orchestration contracts."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from uuid import UUID

from psycopg import AsyncConnection

from lab.search.orchestration import SearchOrchestrator
from lab.search.queue import PostgresJobQueue
from lab.strategy import create_default_registry


async def main() -> None:
    run_id = UUID(sys.argv[1])
    action = sys.argv[2]
    worker_id = f"substitution-{os.getpid()}"
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"],
        autocommit=True,
    ) as connection:
        queue = PostgresJobQueue(connection)
        before = await queue.get_run(run_id)
        if action == "resume":
            assert before["state"] == "paused"
            assert before["next_candidate_index"] == 1
            await queue.resume(run_id)
        orchestrator = SearchOrchestrator(connection, create_default_registry())
        async with asyncio.timeout(45):
            while True:
                state = await queue.get_run(run_id)
                if state["state"] in ("completed", "failed"):
                    break
                if action == "pause" and state["tested"] == 1:
                    assert await queue.request_pause(run_id) == "paused"
                    break
                job = await queue.claim_next(worker_id, run_id=run_id)
                if job is None:
                    await asyncio.sleep(0.02)
                    continue
                if job.job_class == "search_step":
                    assert await orchestrator.handle_step(job, worker_id=worker_id)
                else:
                    assert job.job_class == "candidate_evaluation"
                    assert await orchestrator.handle_candidate(job, worker_id=worker_id)
        after = await queue.get_run(run_id)
        print(
            json.dumps(
                {
                    "pid": os.getpid(),
                    "run_id": str(run_id),
                    "before_cursor": before["next_candidate_index"],
                    "after_cursor": after["next_candidate_index"],
                    "tested": after["tested"],
                    "state": after["state"],
                    "stop_reason": after["stop_reason"],
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
