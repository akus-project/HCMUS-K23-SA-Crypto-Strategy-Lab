from __future__ import annotations

import asyncio
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from lab.market import Candle
from lab.search.orchestration import _evaluate_candidate
from lab.strategy import create_default_registry


@pytest.mark.asyncio
async def test_candidate_evaluation_inputs_are_picklable_for_bounded_process_execution() -> None:
    registry = create_default_registry()
    strategies = (
        registry.create("moving_average", {"fast_window": 1, "slow_window": 2}),
        registry.create("rsi", {"period": 2}),
    )
    start = datetime(2026, 1, 1, tzinfo=UTC)
    history = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(price),
            Decimal(price + 1),
            Decimal(price - 1),
            Decimal(price),
            None,
            True,
        )
        for index, price in enumerate((100, 110, 120, 90, 80))
    ]
    loop = asyncio.get_running_loop()

    with ProcessPoolExecutor(max_workers=1) as executor:
        simulation, metrics = await loop.run_in_executor(
            executor,
            _evaluate_candidate,
            history,
            strategies,
            1000.0,
            0.0,
            0.0,
            "1m",
        )

    assert simulation.initial_equity == 1000
    assert metrics.trade_count >= 0
