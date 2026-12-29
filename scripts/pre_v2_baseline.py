"""Offline, pinned PRE-V2 measurement driver; never contacts a market provider."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import statistics
import threading
import time
import tracemalloc
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import cast
from uuid import UUID

from lab.backtest.engine import simulate
from lab.backtest.evaluation import evaluate
from lab.backtest.experiments import ENGINE_VERSION, ExperimentInput, dataset_hash, source_revision
from lab.backtest.trace import trace_experiment
from lab.market.archive import load_pinned_history
from lab.market.models import Candle
from lab.search.random import RandomCandidateGenerator
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.builtins import MovingAverageStrategy

START = datetime(2026, 1, 1, tzinfo=UTC)
SEED = 42


def definitions(versions: int) -> list[StrategyDefinition]:
    registry = create_default_registry()
    specs: tuple[tuple[str, Callable[[int], dict[str, int]]], ...] = (
        ("moving_average", lambda n: {"fast_window": 2 + n, "slow_window": 12 + n}),
        (
            "rsi",
            lambda n: {"period": 7 + n, "oversold": 25 + n, "overbought": 75 + n},
        ),
        ("bollinger_bands", lambda n: {"period": 10 + n, "standard_deviations": 2}),
        ("support_resistance", lambda n: {"lookback": 10 + n}),
    )
    result = []
    for group, (kind, parameters) in enumerate(specs, start=1):
        strategy_id = UUID(int=group)
        for version in range(1, versions + 1):
            values = parameters(version)
            registry.create(kind, values)
            result.append(
                StrategyDefinition(
                    strategy_id,
                    version,
                    kind,
                    f"benchmark {kind} v{version}",
                    "benchmark",
                    values,
                    registry.parameter_schema(kind),
                )
            )
    return result


def history(length: int) -> list[Candle]:
    return [
        Candle(
            "BTCUSDT",
            "1m",
            START + timedelta(minutes=index),
            Decimal(100 + index % 17),
            Decimal(102 + index % 17),
            Decimal(99 + index % 17),
            Decimal(100 + index % 17),
            None,
            True,
        )
        for index in range(length)
    ]


def select_historical_range(candles: Sequence[Candle], length: int) -> list[Candle]:
    if length < 1 or length > len(candles):
        raise ValueError("requested historical range exceeds available final candles")
    selected = list(candles[:length])
    for index, candle in enumerate(selected):
        if not candle.is_final:
            raise ValueError("historical range requires final candles")
        if (
            candle.timeframe != "5m"
            or candle.symbol != "BTCUSDT"
            or candle.open_time != selected[0].open_time + timedelta(minutes=5 * index)
        ):
            raise ValueError("historical range must be contiguous BTCUSDT 5m candles")
    return selected


def historical_history(directory: Path, length: int) -> list[Candle]:
    candles, _ = load_pinned_history(directory)
    return select_historical_range(candles, length)


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("empty latency sample")
    ordered = sorted(values)
    return ordered[max(0, int(len(ordered) * fraction + 0.999999) - 1)]


def digest(items: object) -> str:
    return hashlib.sha256(
        json.dumps(items, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def generator_trial(count: int) -> dict[str, object]:
    items = definitions(12)
    generator = RandomCandidateGenerator(items, create_default_registry(), seed=SEED)
    start = time.perf_counter()
    candidates = []
    for index in range(count):
        candidate = generator.at(index)
        assert candidate is not None
        candidates.append(candidate.members)
    elapsed = time.perf_counter() - start
    unique = len(set(candidates))
    assert unique == count
    assert generator.at(count) is not None
    return {
        "seconds": elapsed,
        "candidates": count,
        "unique": unique,
        "per_second": count / elapsed,
        "ordered_candidate_sha256": digest(candidates),
    }


def trace_trial(
    count: int, with_trace: bool, *, candles: list[Candle] | None = None
) -> dict[str, object]:
    candles = history(count) if candles is None else candles
    if len(candles) != count:
        raise ValueError("trace range must match the selected candle count")
    timeframe = candles[0].timeframe
    traces: list[tuple[int, str]] = []
    definition = StrategyDefinition(
        UUID(int=1),
        1,
        "moving_average",
        "benchmark trace",
        "benchmark",
        {"fast_window": 3, "slow_window": 12},
        create_default_registry().parameter_schema("moving_average"),
    )

    class PinnedDefinitions:
        async def get(self, strategy_id: UUID, version: int) -> StrategyDefinition:
            if (strategy_id, version) != (definition.strategy_id, definition.version):
                raise KeyError("unexpected strategy version")
            return definition

    inputs = ExperimentInput(
        "BTCUSDT",
        timeframe,
        candles[0].open_time,
        candles[-1].open_time,
        dataset_hash(candles),
        definition.strategy_id,
        definition.version,
        definition.parameters,
        10_000,
        2,
        1,
        SEED,
        ENGINE_VERSION,
        source_revision(),
    )
    observed = simulate(
        candles,
        MovingAverageStrategy(3, 12),
        initial_equity=10_000,
        fees_bps=2,
        slippage_bps=1,
        on_signal=lambda index, _context, signal: traces.append((index, signal.value)),
    )
    peak_rss = 0
    stop = threading.Event()

    def sample_rss() -> None:
        nonlocal peak_rss
        while not stop.is_set():
            status = Path("/proc/self/status").read_text(encoding="ascii")
            rss = next(
                int(line.split()[1]) * 1024
                for line in status.splitlines()
                if line.startswith("VmRSS:")
            )
            peak_rss = max(peak_rss, rss)
            stop.wait(0.005)

    sampler = threading.Thread(target=sample_rss, daemon=True)
    tracemalloc.start()
    sampler.start()
    try:
        start = time.perf_counter()
        if with_trace:
            trace = asyncio.run(
                trace_experiment(inputs, candles, PinnedDefinitions(), create_default_registry())
            )
            assert [
                (index, point.signal.value) for index, point in enumerate(trace.points)
            ] == traces
            simulation = observed
        else:
            simulation = simulate(
                candles,
                MovingAverageStrategy(3, 12),
                initial_equity=10_000,
                fees_bps=2,
                slippage_bps=1,
            )
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
    finally:
        stop.set()
        sampler.join()
        tracemalloc.stop()
    metrics = evaluate(simulation, timeframe=timeframe)
    return {
        "seconds": elapsed,
        "peak_python_bytes": peak,
        "peak_process_rss_bytes": peak_rss,
        "signal_count": len(traces) if with_trace else 0,
        "warmup_signal_count": len(traces),
        "trade_count": len(simulation.trades),
        "trades_sha256": digest(simulation.trades),
        "equity_sha256": digest(simulation.equity),
        "metrics_sha256": digest(metrics),
        "fixture_sha256": digest(candles),
    }


def write_result(path: Path, result: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def trace_scenarios(
    length: int | None, with_trace: bool | None, *, archive_dir: Path | None = None
) -> list[tuple[str, Callable[[], dict[str, object]]]]:
    return [
        (
            f"range-{size}-{'trace' if traced else 'plain'}",
            partial(
                trace_trial,
                size,
                traced,
                **(
                    {"candles": historical_history(archive_dir, size)}
                    if archive_dir is not None
                    else {}
                ),
            ),
        )
        for size in ((length,) if length is not None else (120, 720, 1440))
        for traced in ((with_trace,) if with_trace is not None else (False, True))
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("generator", "trace"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--isolated-trial", action="store_true")
    parser.add_argument("--range", type=int, choices=(120, 720, 1440))
    parser.add_argument("--archive-dir", type=Path)
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--with-trace", action="store_true")
    variant.add_argument("--without-trace", action="store_true")
    args = parser.parse_args()
    if args.isolated_trial and (
        args.trials != 1
        or args.mode != "trace"
        or args.range is None
        or args.with_trace == args.without_trace
    ):
        parser.error("isolated trace trial requires one range, one variant and one trial")
    if not args.isolated_trial and args.trials < 3:
        parser.error("at least three repetitions required")
    if not args.isolated_trial and (
        args.range is not None or args.with_trace or args.without_trace
    ):
        parser.error("range and variant require an isolated trace trial")
    scenarios: list[tuple[str, Callable[[], dict[str, object]]]] = (
        [("generator-only-10000", lambda: generator_trial(10_000))]
        if args.mode == "generator"
        else trace_scenarios(
            args.range if args.isolated_trial else None,
            args.with_trace if args.isolated_trial else None,
            archive_dir=args.archive_dir,
        )
    )
    scenarios_result: dict[str, object] = {}
    results: dict[str, object] = {
        "mode": args.mode,
        "seed": SEED,
        "source": "deterministic synthetic fixture; no provider or historical archive",
        "image": os.environ.get("BENCHMARK_IMAGE", "unrecorded"),
        "scenarios": scenarios_result,
    }
    if args.archive_dir is not None:
        if args.mode != "trace":
            parser.error("historical archive is only used for trace trials")
        results["source"] = "pinned Binance Vision BTCUSDT 5m archive; final prefix"
    for name, run in scenarios:
        samples = [run() for _ in range(args.trials)]
        scenarios_result[name] = {
            "samples": samples,
            "median_seconds": statistics.median(
                cast(float, sample["seconds"]) for sample in samples
            ),
            "p95_seconds": percentile([cast(float, sample["seconds"]) for sample in samples], 0.95),
        }
        write_result(args.out, results)


if __name__ == "__main__":
    main()
