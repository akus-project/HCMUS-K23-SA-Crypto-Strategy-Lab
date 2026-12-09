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
