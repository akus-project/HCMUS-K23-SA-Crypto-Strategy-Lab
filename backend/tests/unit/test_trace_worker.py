from __future__ import annotations

import asyncio
import os
import signal
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from multiprocessing import get_context
from types import MappingProxyType
from typing import Any
from uuid import uuid4

import pytest

from lab.backtest.experiments import ExperimentInput, dataset_hash
from lab.backtest.trace import HistoricalTrace, TracePoint, TraceUnavailable, TraceUnavailableReason
from lab.market import Candle
from lab.strategy.domain import Signal
from lab.trace import worker
from lab.trace.persistence import PAGE_SIZE
from lab.trace.queue import _verify_staged_pages


def _ignore_termination(ready: object) -> None:
    os.setsid()
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    ready.set()
    while True:
        time.sleep(1)


async def _start_termination_ignoring_process() -> Any:
    context = get_context("spawn")
    ready = context.Event()
    process = context.Process(target=_ignore_termination, args=(ready,), daemon=False)
    process.start()
    if not await asyncio.to_thread(ready.wait, 10):
        if process.is_alive():
            process.terminate()
            process.join(timeout=0.1)
            if process.is_alive():
                process.kill()
        process.join()
        pytest.fail(f"child process did not become ready (exit code {process.exitcode})")
    return process


def _fixture() -> tuple[ExperimentInput, list[Candle], HistoricalTrace]:
    start = datetime(2030, 1, 1, tzinfo=UTC)
    candles = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal("100"),
            Decimal("101"),
            Decimal("99"),
            Decimal("100"),
            Decimal("2"),
            True,
        )
        for index in range(5)
    ]
    inputs = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=candles[0].open_time,
        dataset_end=candles[-1].open_time,
        dataset_hash=dataset_hash(candles),
        strategy_definition_id=uuid4(),
        strategy_version=1,
        parameters={"fast_window": 1, "slow_window": 2},
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        seed=17,
        engine_version="test-engine",
        code_revision="test-revision",
    )
    trace = HistoricalTrace(
        symbol=inputs.symbol,
        timeframe=inputs.timeframe,
        dataset_start=inputs.dataset_start,
        dataset_end=inputs.dataset_end,
        dataset_hash=inputs.dataset_hash,
        points=(
            TracePoint(
                candle_open_time=candles[0].open_time,
                signal_close_time=candles[0].open_time + timedelta(minutes=1),
                next_open_time=candles[1].open_time,
                signal=Signal.HOLD,
                indicators=MappingProxyType({}),
                position=None,
            ),
        ),
    )
    return inputs, candles, trace


def test_publish_validation_preserves_decimal_dataset_identity() -> None:
    start = datetime(2030, 1, 1, tzinfo=UTC)
    candles = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal("87648.21000000"),
            Decimal("87701.91000000"),
            Decimal("87632.74000000"),
            Decimal("87701.91000000"),
            Decimal("18.44460000"),
            True,
        )
        for index in range(3)
    ]
    inputs = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=candles[0].open_time,
        dataset_end=candles[-1].open_time,
        dataset_hash=dataset_hash(candles),
        strategy_definition_id=uuid4(),
        strategy_version=1,
        parameters={"fast_window": 1, "slow_window": 2},
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        seed=17,
        engine_version="test-engine",
        code_revision="test-revision",
    )
    points = tuple(
        TracePoint(
            candle_open_time=candles[index].open_time,
            signal_close_time=candles[index].open_time + timedelta(minutes=1),
            next_open_time=candles[index + 1].open_time,
            signal=Signal.HOLD,
            indicators=MappingProxyType({}),
            position=None,
        )
        for index in range(len(candles) - 1)
    )
    trace = HistoricalTrace(
        symbol=inputs.symbol,
        timeframe=inputs.timeframe,
        dataset_start=inputs.dataset_start,
        dataset_end=inputs.dataset_end,
        dataset_hash=inputs.dataset_hash,
        points=points,
    )
    pages, manifest = worker._serialize_trace(uuid4(), inputs, candles, trace)
    staged = [
        (
            page["page_index"],
            inputs.symbol,
            inputs.timeframe,
            inputs.dataset_start,
            inputs.dataset_end,
            inputs.dataset_hash,
            len(pages),
            PAGE_SIZE,
            page["candles"],
            page["points"],
            page["candle_payload_bytes"],
            page["point_payload_bytes"],
        )
        for page in pages
    ]

    _verify_staged_pages(inputs, staged, manifest)


def test_trace_serialization_rejects_a_page_over_one_mib() -> None:
    inputs, candles, trace = _fixture()
    indicators = MappingProxyType({f"indicator_{index:08d}_ema": 1.0 for index in range(45_000)})
    oversized_trace = HistoricalTrace(
        symbol=trace.symbol,
        timeframe=trace.timeframe,
        dataset_start=trace.dataset_start,
        dataset_end=trace.dataset_end,
        dataset_hash=trace.dataset_hash,
        points=(
            TracePoint(
                candle_open_time=candles[0].open_time,
                signal_close_time=candles[0].open_time + timedelta(minutes=1),
                next_open_time=candles[1].open_time,
                signal=Signal.HOLD,
                indicators=indicators,
                position=None,
            ),
        ),
    )

    with pytest.raises(TraceUnavailable) as unavailable:
        worker._serialize_trace(uuid4(), inputs, candles, oversized_trace)

    assert unavailable.value.reason == TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE


def test_trace_serialization_rejects_an_artifact_over_sixteen_mib(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs, candles, trace = _fixture()
    monkeypatch.setattr(worker, "MAX_ARTIFACT_BYTES", 1)

    with pytest.raises(TraceUnavailable) as unavailable:
        worker._serialize_trace(uuid4(), inputs, candles, trace)

    assert unavailable.value.reason == TraceUnavailableReason.TRACE_ARTIFACT_TOO_LARGE


@pytest.mark.asyncio
async def test_trace_deadline_force_kills_and_reaps_the_child_process_group() -> None:
    process = await _start_termination_ignoring_process()

    outcome = await worker._supervise_trace_process(
        process,
        stop=asyncio.Event(),
        lease_lost=asyncio.Event(),
        deadline=time.monotonic() + 0.05,
        cleanup_grace_seconds=0.05,
    )

    assert outcome == "deadline"
    assert not process.is_alive()
    assert process.exitcode is not None


@pytest.mark.asyncio
async def test_trace_lease_loss_kills_and_reaps_the_child_before_returning() -> None:
    process = await _start_termination_ignoring_process()
    lease_lost = asyncio.Event()
    lease_lost.set()

    outcome = await worker._supervise_trace_process(
        process,
        stop=asyncio.Event(),
        lease_lost=lease_lost,
        deadline=time.monotonic() + 10,
        cleanup_grace_seconds=0.05,
    )

    assert outcome == "lease_lost"
    assert not process.is_alive()
    assert process.exitcode is not None


@pytest.mark.asyncio
async def test_worker_shutdown_kills_and_reaps_the_child_before_returning() -> None:
    process = await _start_termination_ignoring_process()
    stop = asyncio.Event()
    stop.set()

    outcome = await worker._supervise_trace_process(
        process,
        stop=stop,
        lease_lost=asyncio.Event(),
        deadline=time.monotonic() + 10,
        cleanup_grace_seconds=0.05,
    )

    assert outcome == "cancelled"
    assert not process.is_alive()
    assert process.exitcode is not None
