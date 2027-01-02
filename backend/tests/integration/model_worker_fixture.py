"""Bounded child process driving the real model-worker loop with a fixture analyzer."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path

from psycopg import AsyncConnection

from lab.news.analyzer import FixedSentimentAnalyzer
from lab.news.classification import (
    CLASSIFICATION_BATCH_LIMIT,
    ModelClassificationWorker,
    PostgresClassificationJobQueue,
)
from lab.news.sentiment import SentimentProbabilities


async def main() -> None:
    model_version = sys.argv[1]
    mode = sys.argv[2]
    marker = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    release = threading.Event()

    def analyze(text: str) -> SentimentProbabilities:
        if mode == "blocking":
            if marker is not None:
                marker.write_text("entered", encoding="utf-8")
            release.wait(timeout=120)
        return SentimentProbabilities(positive=0.9, neutral=0.05, negative=0.05)

    analyzer = FixedSentimentAnalyzer(handler=analyze, model_version=model_version)
    worker_id = f"model-fixture-{os.getpid()}"
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], connect_timeout=2
    ) as connection:
        worker = ModelClassificationWorker(
            queue=PostgresClassificationJobQueue(connection),
            analyzer=analyzer,
            worker_id=worker_id,
            batch_limit=CLASSIFICATION_BATCH_LIMIT,
        )
        while True:
            result = await worker.run_cycle(now=datetime.now(UTC))
            print(json.dumps(result.as_dict()), flush=True)
            if result.attempted == 0 and result.enqueued == 0:
                await asyncio.sleep(0.05)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(main())
