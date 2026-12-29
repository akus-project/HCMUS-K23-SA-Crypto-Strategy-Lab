from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from test_backtest import candles

from lab.backtest.experiments import dataset_hash
from lab.market import Candle


def test_dataset_hash_is_stable_and_sensitive_to_exact_candle_content() -> None:
    history: list[Candle] = candles()
    assert dataset_hash(history) == dataset_hash(list(history))
    changed = list(history)
    changed[1] = replace(changed[1], close=Decimal("110.01"))
    assert dataset_hash(history) != dataset_hash(changed)
    changed[1] = replace(history[1], volume=None)
    assert dataset_hash(history) != dataset_hash(changed)
    changed[1] = replace(history[1], open_time=datetime(2026, 1, 1, 0, 1))
    with pytest.raises(ValueError, match="timezone-aware"):
        dataset_hash(changed)


def test_experiment_identity_records_all_inputs_without_reusing_result() -> None:
    from lab.backtest.experiments import ExperimentInput

    history = candles()
    identity = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=history[0].open_time,
        dataset_end=history[-1].open_time,
        dataset_hash=dataset_hash(history),
        strategy_definition_id=uuid4(),
        strategy_version=2,
        parameters={"lookback": 4},
        initial_equity=1000,
        fees_bps=2,
        slippage_bps=1,
        seed=13,
        engine_version="1",
        code_revision="fixture-revision",
    )
    assert identity.dataset_hash == dataset_hash(history)
    assert identity.strategy_version == 2
    assert identity.seed == 13


def test_experiment_parameters_are_an_immutable_nested_snapshot() -> None:
    from lab.backtest.experiments import ExperimentInput

    history = candles()
    child = {"strategy_id": str(uuid4()), "version": 1}
    parameters = {"children": [child], "policy": {"type": "majority"}}
    identity = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=history[0].open_time,
        dataset_end=history[-1].open_time,
        dataset_hash=dataset_hash(history),
        strategy_definition_id=uuid4(),
        strategy_version=1,
        parameters=parameters,
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        seed=0,
        engine_version="1",
        code_revision="fixture",
    )
    child["version"] = 2
    assert identity.parameters["children"][0]["version"] == 1


@pytest.mark.asyncio
async def test_experiment_repository_preserves_versioned_provenance_and_legacy_none() -> None:
    from datetime import UTC

    from lab.backtest.engine import simulate
    from lab.backtest.evaluation import evaluate
    from lab.backtest.experiments import ENGINE_VERSION, ExperimentInput, ExperimentRepository
    from lab.strategy import MovingAverageStrategy

    history = candles()
    sim = simulate(
        history,
        MovingAverageStrategy(fast_window=1, slow_window=2),
        initial_equity=1000.0,
        fees_bps=0.0,
        slippage_bps=0.0,
    )
    metrics = evaluate(sim, timeframe="1m")
    stored_rows: dict[object, tuple[object, ...]] = {}

    class FakeCursor:
        def __init__(self, row: object = None, rows: list[object] | None = None) -> None:
            self._row = row
            self._rows = rows or []

        async def fetchone(self) -> object:
            return self._row

        async def fetchall(self) -> list[object]:
            return self._rows

    class FakeTransaction:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(self, *args: object) -> None:
            return None

    class FakeConnection:
        def transaction(self) -> FakeTransaction:
            return FakeTransaction()

        async def execute(self, sql: str, params: tuple[object, ...]) -> FakeCursor:
            if "INSERT INTO experiments" in sql:
                stored_rows[params[0]] = params
                return FakeCursor()
            if "FROM experiments WHERE id = %s" in " ".join(sql.split()):
                row = stored_rows[params[0]]
                if row[-1] != params[1]:
                    return FakeCursor()
                return FakeCursor(
                    (
                        row[1],
                        row[2],
                        row[3],
                        row[4],
                        row[5],
                        row[6],
                        row[7],
                        row[8].obj,  # type: ignore[attr-defined]
                        row[9],
                        row[10],
                        row[11],
                        row[12],
                        row[13],
                        row[14].obj,  # type: ignore[attr-defined]
                    )
                )
            return FakeCursor(rows=[])

    repo = ExperimentRepository(FakeConnection())  # type: ignore[arg-type]

    legacy_input = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=history[0].open_time,
        dataset_end=history[-1].open_time,
        dataset_hash=dataset_hash(history),
        strategy_definition_id=uuid4(),
        strategy_version=1,
        parameters={"fast_window": 1, "slow_window": 2},
        initial_equity=1000.0,
        fees_bps=0.0,
        slippage_bps=0.0,
        seed=1,
        engine_version=ENGINE_VERSION,
        code_revision="legacy-rev",
    )
    legacy_id = await repo.add(legacy_input, sim, metrics)
    loaded_legacy, _, _ = await repo.get(legacy_id)
    assert loaded_legacy.provenance is None

    provenance = {
        "children": [{"strategy_id": str(uuid4()), "version": 1}],
        "dataset_start": history[0].open_time.astimezone(UTC).isoformat(),
        "dataset_end": history[-1].open_time.astimezone(UTC).isoformat(),
        "dataset_hash": dataset_hash(history),
        "combination_policy": "majority",
        "algorithm_id": "lexicographic_composite",
        "algorithm_version": "1",
        "seed": 1,
        "cursor_format": "index:v1",
        "candidate_index": 0,
        "initial_equity": 1000.0,
        "fees_bps": 0.0,
        "slippage_bps": 0.0,
        "engine_version": ENGINE_VERSION,
        "source_digest": "abc123",
    }
    versioned_input = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=history[0].open_time,
        dataset_end=history[-1].open_time,
        dataset_hash=dataset_hash(history),
        strategy_definition_id=uuid4(),
        strategy_version=1,
        parameters={"children": provenance["children"], "policy": "majority"},
        initial_equity=1000.0,
        fees_bps=0.0,
        slippage_bps=0.0,
        seed=1,
        engine_version=ENGINE_VERSION,
        code_revision="abc123",
        provenance=provenance,
    )
    versioned_id = await repo.add(versioned_input, sim, metrics)
    loaded_versioned, _, _ = await repo.get(versioned_id)
    assert loaded_versioned.provenance is not None
    assert loaded_versioned.provenance["algorithm_id"] == "lexicographic_composite"
    assert loaded_versioned.provenance["source_digest"] == "abc123"
