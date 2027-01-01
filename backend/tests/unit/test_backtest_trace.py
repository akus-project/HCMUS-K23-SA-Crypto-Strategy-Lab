from __future__ import annotations

import importlib.util
import inspect
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from test_backtest import candles

from lab.backtest.engine import simulate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    dataset_hash,
    source_revision,
)
from lab.market import Candle
from lab.strategy.builtins import MovingAverageStrategy
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.domain import Signal, StrategyContext
from lab.strategy.registry import create_default_registry

_BASELINE_CODE_REVISION = "50fea9f209063f8b55abef41c36b22985e50ff16818ad595d10bad627354bda0"


class StaticDefinitions:
    def __init__(self, definition: StrategyDefinition) -> None:
        self.definition = definition
        self.calls = 0

    async def get(self, strategy_id: UUID, version: int) -> StrategyDefinition:
        self.calls += 1
        if strategy_id != self.definition.strategy_id or version != self.definition.version:
            raise ValueError("strategy definition not found")
        return self.definition


def moving_average_definition(
    parameters: dict[str, int] | None = None,
) -> StrategyDefinition:
    return StrategyDefinition(
        strategy_id=uuid4(),
        version=2,
        strategy_type="moving_average",
        name="Trace fixture",
        category="trend",
        parameters=parameters or {"fast_window": 1, "slow_window": 2},
        params_schema={
            "type": "object",
            "properties": {
                "fast_window": {"type": "integer", "minimum": 1},
                "slow_window": {"type": "integer", "minimum": 2},
            },
            "required": ["fast_window", "slow_window"],
            "additionalProperties": False,
        },
    )


def experiment_inputs(history: list[Candle], definition: StrategyDefinition) -> ExperimentInput:
    return ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=history[0].open_time,
        dataset_end=history[-1].open_time,
        dataset_hash=dataset_hash(history),
        strategy_definition_id=definition.strategy_id,
        strategy_version=definition.version,
        parameters=definition.parameters,
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        seed=13,
        engine_version=ENGINE_VERSION,
        code_revision=_BASELINE_CODE_REVISION,
    )


def trace_module():
    assert importlib.util.find_spec("lab.backtest.trace") is not None, (
        "the provenance-verified trace module is missing"
    )
    from lab.backtest import trace

    return trace


@pytest.mark.asyncio
async def test_trace_reuses_engine_signals_and_separates_close_from_next_open() -> None:
    trace = trace_module()
    history = candles()
    definition = moving_average_definition()

    result = await trace.trace_experiment(
        experiment_inputs(history, definition),
        history,
        StaticDefinitions(definition),
        create_default_registry(),
    )

    assert [point.signal for point in result.points] == [
        Signal.HOLD,
        Signal.BUY,
        Signal.BUY,
        Signal.SELL,
    ]
    first = result.points[0]
    assert first.candle_open_time == history[0].open_time
    assert first.signal_close_time == datetime(2026, 1, 1, 0, 1, tzinfo=UTC)
    assert first.next_open_time == history[1].open_time
    buy = result.points[1]
    assert buy.candle_open_time == datetime(2026, 1, 1, 0, 1, tzinfo=UTC)
    assert buy.signal_close_time == datetime(2026, 1, 1, 0, 2, tzinfo=UTC)
    assert buy.next_open_time == datetime(2026, 1, 1, 0, 2, tzinfo=UTC)
    assert result.points[-1].candle_open_time == history[-2].open_time
    assert [point.position for point in result.points] == [None, None, "long", "long"]
    assert result.dataset_hash == dataset_hash(history)


@pytest.mark.asyncio
async def test_trace_preserves_indicator_warmup_and_final_candle_behavior() -> None:
    trace = trace_module()
    history = candles()
    definition = moving_average_definition({"fast_window": 2, "slow_window": 3})

    result = await trace.trace_experiment(
        experiment_inputs(history, definition),
        history,
        StaticDefinitions(definition),
        create_default_registry(),
    )

    assert len(result.points) == len(history) - 1
    assert result.points[0].indicators == {}
    assert result.points[1].indicators == {"sma:2": 105}
    assert result.points[2].indicators == {"sma:2": 115, "sma:3": 110}
    assert result.points[-1].candle_open_time == history[-2].open_time


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("changed_close", "dataset_mismatch"),
        ("wrong_symbol", "dataset_mismatch"),
        ("wrong_experiment_symbol", "dataset_mismatch"),
        ("missing_candle", "incomplete_history"),
        ("reordered", "incomplete_history"),
        ("unfinished_candle", "incomplete_history"),
        ("wrong_timeframe", "incomplete_history"),
        ("extended_range", "incomplete_history"),
    ],
)
async def test_trace_rejects_changed_missing_or_mismatched_candles(case: str, reason: str) -> None:
    trace = trace_module()
    history = candles()
    definition = moving_average_definition()
    inputs = experiment_inputs(history, definition)
    supplied = list(history)

    if case == "changed_close":
        supplied[1] = replace(supplied[1], close=supplied[1].close + 1)
    elif case == "wrong_symbol":
        supplied[1] = replace(supplied[1], symbol="ETHUSDT")
    elif case == "wrong_experiment_symbol":
        inputs = replace(inputs, symbol="ETHUSDT")
    elif case == "missing_candle":
        supplied.pop(2)
    elif case == "reordered":
        supplied.reverse()
    elif case == "unfinished_candle":
        supplied[1] = replace(supplied[1], is_final=False)
    elif case == "wrong_timeframe":
        supplied[1] = replace(supplied[1], timeframe="5m")
    else:
        inputs = replace(inputs, dataset_end=inputs.dataset_end + timedelta(minutes=1))

    definitions = StaticDefinitions(definition)
    with pytest.raises(trace.TraceUnavailable) as unavailable:
        await trace.trace_experiment(inputs, supplied, definitions, create_default_registry())

    assert unavailable.value.reason == reason
    assert definitions.calls == 0


@pytest.mark.asyncio
async def test_trace_rejects_incompatible_provenance_and_strategy_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trace = trace_module()
    history = candles()
    definition = moving_average_definition()
    inputs = experiment_inputs(history, definition)

    for mismatch, reason in (
        (replace(inputs, engine_version="unsupported"), "engine_provenance_mismatch"),
        (
            replace(inputs, code_revision="unrecognized-source-revision"),
            "engine_provenance_mismatch",
        ),
        (
            replace(inputs, strategy_definition_id=uuid4()),
            "strategy_identity_mismatch",
        ),
        (
            replace(inputs, strategy_version=definition.version + 1),
            "strategy_identity_mismatch",
        ),
        (
            replace(inputs, parameters={"fast_window": 2, "slow_window": 3}),
            "strategy_identity_mismatch",
        ),
    ):
        with pytest.raises(trace.TraceUnavailable) as unavailable:
            await trace.trace_experiment(
                mismatch,
                history,
                StaticDefinitions(definition),
                create_default_registry(),
            )
        assert unavailable.value.reason == reason

    monkeypatch.setattr(
        trace, "_replay_compatibility_fingerprint", lambda: "unverified-fingerprint"
    )
    with pytest.raises(trace.TraceUnavailable) as unavailable:
        await trace.trace_experiment(
            inputs,
            history,
            StaticDefinitions(definition),
            create_default_registry(),
        )
    assert unavailable.value.reason == "engine_provenance_mismatch"

    current_revision_inputs = replace(inputs, code_revision=source_revision())
    accepted_current = await trace.trace_experiment(
        current_revision_inputs,
        history,
        StaticDefinitions(definition),
        create_default_registry(),
    )
    assert accepted_current.points


def test_simulation_is_unchanged_when_signal_observer_is_used() -> None:
    assert "on_signal" in inspect.signature(simulate).parameters
    history = candles()
    strategy = MovingAverageStrategy(1, 2)
    observed: list[tuple[int, StrategyContext, Signal]] = []
    options = {
        "initial_equity": 1000,
        "fees_bps": 0,
        "slippage_bps": 0,
    }

    without_observer = simulate(history, strategy, **options)
    with_observer = simulate(
        history,
        strategy,
        on_signal=lambda index, context, signal: observed.append((index, context, signal)),
        **options,
    )

    assert with_observer == without_observer
    assert [index for index, _, _ in observed] == [0, 1, 2, 3]
    assert [signal for _, _, signal in observed] == [
        Signal.HOLD,
        Signal.BUY,
        Signal.BUY,
        Signal.SELL,
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "archived_revision",
    [
        _BASELINE_CODE_REVISION,
        "94cca5c87d1d0656e55dda26c12770e5a8da1bbdc3bf2fa76a4cdbf33d3ec9c8",
    ],
)
async def test_archived_and_current_provenance_replay_identically(archived_revision: str) -> None:
    trace = trace_module()
    definition = moving_average_definition()
    inputs = replace(experiment_inputs(candles(), definition), code_revision=archived_revision)
    assert trace._REPLAY_COMPATIBLE_FINGERPRINT == (
        "1a100d2a66376482f94621d3bad831375e06fbc2aeb89d6156e0001a38661507"
    )
    assert trace._replay_compatibility_fingerprint() == (
        "dd32b83bf2405bb4a21dc3bb8f99fd1e6f4fa7b08ede6ace66155b88e8398218"
    )
    archived = await trace.trace_experiment(
        inputs,
        candles(),
        StaticDefinitions(definition),
        create_default_registry(),
    )
    current = await trace.trace_experiment(
        replace(inputs, code_revision=source_revision()),
        candles(),
        StaticDefinitions(definition),
        create_default_registry(),
    )
    assert archived == current
    assert inputs.code_revision == archived_revision


def test_observer_replay_uses_immutable_shared_history_prefixes() -> None:
    class RecordingStrategy:
        def __init__(self) -> None:
            self.contexts: list[StrategyContext] = []

        def analyze(self, context: StrategyContext) -> Signal:
            self.contexts.append(context)
            return Signal.HOLD

    history = candles()
    traced_strategy = RecordingStrategy()
    simulate(
        history,
        traced_strategy,
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        on_signal=lambda *_: None,
    )

    assert [len(context.candles) for context in traced_strategy.contexts] == [1, 2, 3, 4]
    shared_history = getattr(traced_strategy.contexts[0].candles, "_source", None)
    assert shared_history is not None, "observer replay should share append-only prefix storage"
    assert all(
        getattr(context.candles, "_source", None) is shared_history
        for context in traced_strategy.contexts
    )
    assert len(traced_strategy.contexts[0].candles) == 1
    assert traced_strategy.contexts[0].candles[0].close == float(history[0].close)

    ordinary_strategy = RecordingStrategy()
    simulate(
        history,
        ordinary_strategy,
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
    )
    ordinary_shared_history = getattr(ordinary_strategy.contexts[0].candles, "_source", None)
    assert ordinary_shared_history is not None, (
        "ordinary replay should also share append-only prefix storage"
    )
    assert all(
        getattr(context.candles, "_source", None) is ordinary_shared_history
        for context in ordinary_strategy.contexts
    )
    assert [len(context.candles) for context in ordinary_strategy.contexts] == [1, 2, 3, 4]
    assert [tuple(context.candles) for context in ordinary_strategy.contexts] == [
        tuple(context.candles) for context in traced_strategy.contexts
    ]
    assert ordinary_strategy.contexts[0].candles[0] is ordinary_strategy.contexts[-1].candles[0]
    for size, context in enumerate(ordinary_strategy.contexts, 1):
        assert len(context.candles) == size
        with pytest.raises(IndexError):
            _ = context.candles[size]
