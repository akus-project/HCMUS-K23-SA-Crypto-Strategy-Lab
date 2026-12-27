from __future__ import annotations

from dataclasses import dataclass

import pytest

from lab.strategy import (
    BollingerBandsStrategy,
    CompositeStrategy,
    MajorityPolicy,
    MovingAverageStrategy,
    RsiStrategy,
    Signal,
    Strategy,
    StrategyContext,
    StrategyDefinition,
    SupportResistanceStrategy,
    WeightedPolicy,
    create_default_registry,
)


@dataclass(frozen=True)
class Candle:
    high: float
    low: float
    close: float


class FixedStrategy:
    def __init__(self, signal: Signal) -> None:
        self.signal = signal

    def analyze(self, context: StrategyContext) -> Signal:
        return self.signal


def context(
    closes: list[float], highs: list[float] | None = None, lows: list[float] | None = None
) -> StrategyContext:
    highs = highs or closes
    lows = lows or closes
    return StrategyContext(
        symbol="BTCUSDT",
        timeframe="1m",
        candles=tuple(
            Candle(high=high, low=low, close=close)
            for high, low, close in zip(highs, lows, closes, strict=True)
        ),
    )


def test_strategy_registry_accepts_a_test_only_strategy_without_engine_changes() -> None:
    registry = create_default_registry()
    registry.register("test.always_buy", lambda parameters: FixedStrategy(Signal.BUY))

    strategy: Strategy = registry.create("test.always_buy")

    assert strategy.analyze(context([1.0])) is Signal.BUY
    assert (
        registry.create("moving_average", {"fast_window": 2, "slow_window": 3}).analyze(
            context([1.0, 2.0, 3.0])
        )
        is Signal.BUY
    )


@pytest.mark.parametrize(
    ("strategy", "prices", "expected"),
    [
        (MovingAverageStrategy(fast_window=2, slow_window=3), [1, 2, 3], Signal.BUY),
        (MovingAverageStrategy(fast_window=2, slow_window=3), [3, 2, 1], Signal.SELL),
        (MovingAverageStrategy(fast_window=2, slow_window=3), [1, 1, 1], Signal.HOLD),
        (RsiStrategy(period=3, oversold=30, overbought=70), [1, 2, 3, 4], Signal.SELL),
        (RsiStrategy(period=3, oversold=30, overbought=70), [4, 3, 2, 1], Signal.BUY),
        (BollingerBandsStrategy(period=3, standard_deviations=1.0), [10, 10, 20], Signal.SELL),
        (BollingerBandsStrategy(period=3, standard_deviations=1.0), [10, 10, 0], Signal.BUY),
        (SupportResistanceStrategy(lookback=3), [8, 8, 8, 11], Signal.BUY),
        (SupportResistanceStrategy(lookback=3), [8, 8, 8, 5], Signal.SELL),
    ],
)
def test_builtin_strategies_return_configured_signals(
    strategy: Strategy, prices: list[float], expected: Signal
) -> None:
    assert strategy.analyze(context(prices)) is expected


@pytest.mark.parametrize(
    "strategy",
    [
        MovingAverageStrategy(fast_window=2, slow_window=3),
        RsiStrategy(period=3),
        BollingerBandsStrategy(period=3),
        SupportResistanceStrategy(lookback=3),
    ],
)
def test_builtins_return_hold_when_required_history_is_missing(strategy: Strategy) -> None:
    assert strategy.analyze(context([1.0, 2.0])) is Signal.HOLD


def test_strategy_context_requires_symbol_and_timeframe() -> None:
    with pytest.raises(ValueError):
        StrategyContext(symbol="", timeframe="1m", candles=())


def test_empty_or_incomplete_market_input_returns_hold() -> None:
    empty = StrategyContext(symbol="BTCUSDT", timeframe="1m", candles=())
    assert MovingAverageStrategy(fast_window=1, slow_window=2).analyze(empty) is Signal.HOLD

    @dataclass(frozen=True)
    class IncompleteCandle:
        close: float

    incomplete = StrategyContext(
        symbol="BTCUSDT", timeframe="1m", candles=(IncompleteCandle(1), IncompleteCandle(2))
    )
    assert SupportResistanceStrategy(lookback=1).analyze(incomplete) is Signal.HOLD


def test_registry_rejects_duplicate_registration() -> None:
    registry = create_default_registry()

    with pytest.raises(ValueError, match="already registered"):
        registry.register("moving_average", lambda parameters: FixedStrategy(Signal.BUY))


def test_composites_handle_majority_ties_and_weight_thresholds() -> None:
    strategies = {
        "buy": FixedStrategy(Signal.BUY),
        "sell": FixedStrategy(Signal.SELL),
        "hold": FixedStrategy(Signal.HOLD),
    }
    majority = CompositeStrategy(
        (strategies["buy"], strategies["buy"], strategies["hold"]), MajorityPolicy()
    )
    tie = CompositeStrategy((strategies["buy"], strategies["sell"]), MajorityPolicy())
    weighted = CompositeStrategy(
        (strategies["buy"], strategies["sell"], strategies["hold"]),
        WeightedPolicy((0.8, 0.2, 1.0), positive_threshold=0.3, negative_threshold=-0.3),
    )

    assert majority.analyze(context([1])) is Signal.BUY
    assert tie.analyze(context([1])) is Signal.HOLD
    assert weighted.analyze(context([1])) is Signal.BUY


def test_weighted_threshold_boundaries_return_hold() -> None:
    composite = CompositeStrategy(
        (FixedStrategy(Signal.BUY), FixedStrategy(Signal.HOLD)),
        WeightedPolicy((0.5, 0.0), positive_threshold=0.5, negative_threshold=-0.5),
    )

    assert composite.analyze(context([1])) is Signal.HOLD


def test_independent_majority_and_weighted_policy_examples() -> None:
    buy, sell, hold = (FixedStrategy(signal) for signal in (Signal.BUY, Signal.SELL, Signal.HOLD))
    assert CompositeStrategy((buy, buy, hold), MajorityPolicy()).analyze(context([1])) is Signal.BUY
    assert CompositeStrategy((buy, sell), MajorityPolicy()).analyze(context([1])) is Signal.HOLD
    # (0.2 - 0.3 + 0.5) / (0.2 + 0.3 + 0.5) = 0.4, strictly above 0.3.
    assert (
        CompositeStrategy((buy, sell, buy), WeightedPolicy((0.2, 0.3, 0.5))).analyze(context([1]))
        is Signal.BUY
    )
    threshold = WeightedPolicy((0.1, 0.2), positive_threshold=0.3, negative_threshold=-0.3)
    assert CompositeStrategy((buy, buy), threshold).analyze(context([1])) is Signal.HOLD
    assert CompositeStrategy((sell, sell), threshold).analyze(context([1])) is Signal.HOLD


def test_strategy_definition_revision_preserves_prior_version_and_parameters() -> None:
    schema = create_default_registry().parameter_schema("moving_average")
    first = StrategyDefinition.create(
        "moving_average", "Moving Average", {"fast_window": 5, "slow_window": 10}, schema, "trend"
    )
    second = first.revise({"fast_window": 8, "slow_window": 12})

    assert first.version == 1
    assert second.version == 2
    assert first.parameters["fast_window"] == 5
    assert second.parameters["fast_window"] == 8
    with pytest.raises(TypeError):
        first.parameters["fast"] = 10  # type: ignore[index]


def test_weighted_policy_returns_sell_below_negative_threshold() -> None:
    composite = CompositeStrategy(
        (FixedStrategy(Signal.SELL), FixedStrategy(Signal.HOLD)),
        WeightedPolicy((0.6, 0.0), positive_threshold=0.3, negative_threshold=-0.3),
    )

    assert composite.analyze(context([1])) is Signal.SELL


def test_registry_rejects_unknown_and_mistyped_parameters() -> None:
    registry = create_default_registry()

    with pytest.raises(ValueError, match="unknown strategy parameters"):
        registry.create("moving_average", {"not_a_window": 3})
    with pytest.raises(ValueError, match="fast_window must be an integer"):
        registry.create("moving_average", {"fast_window": 1.5})


def test_strategy_definition_deeply_freezes_json_parameters() -> None:
    parameters = {"bands": [{"period": 5}]}
    definition = StrategyDefinition.create("custom", "Custom", parameters, {"type": "object"})
    parameters["bands"][0]["period"] = 9

    assert definition.parameters["bands"][0]["period"] == 5
    with pytest.raises(TypeError):
        definition.parameters["bands"][0]["period"] = 7


def test_strategy_context_snapshots_market_values() -> None:
    @dataclass
    class MutableCandle:
        high: float
        low: float
        close: float

    source = MutableCandle(2.0, 1.0, 1.5)
    result = StrategyContext("BTCUSDT", "1m", (source,))
    source.close = 99.0

    assert result.candles[0].close == 1.5


def test_moving_average_ignores_invalid_closes_before_its_window() -> None:
    @dataclass(frozen=True)
    class RawCandle:
        high: float
        low: float
        close: float

    values = (RawCandle(0, 0, float("nan")), RawCandle(2, 2, 2), RawCandle(3, 3, 3))
    market = StrategyContext("BTCUSDT", "1m", values)

    assert MovingAverageStrategy(1, 2).analyze(market) is Signal.BUY


def test_weighted_decimal_thresholds_are_inclusive_on_both_sides() -> None:
    positive = CompositeStrategy(
        (FixedStrategy(Signal.BUY), FixedStrategy(Signal.BUY)),
        WeightedPolicy((0.1, 0.2), positive_threshold=0.3, negative_threshold=-0.3),
    )
    negative = CompositeStrategy(
        (FixedStrategy(Signal.SELL), FixedStrategy(Signal.SELL)),
        WeightedPolicy((0.1, 0.2), positive_threshold=0.3, negative_threshold=-0.3),
    )

    assert positive.analyze(context([1])) is Signal.HOLD
    assert negative.analyze(context([1])) is Signal.HOLD


def test_registry_exposes_and_enforces_parameter_schema() -> None:
    registry = create_default_registry()
    schema = registry.parameter_schema("moving_average")

    assert schema["properties"]["fast_window"]["type"] == "integer"
    with pytest.raises(ValueError, match="fast_window"):
        registry.create("moving_average", {"fast_window": 0})


def test_strategy_definition_requires_object_parameters_and_bounded_names() -> None:
    with pytest.raises(ValueError, match="parameters must be an object"):
        StrategyDefinition.create("rsi", "RSI", [], {"type": "object"})  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="name must be at most 120"):
        StrategyDefinition.create("rsi", "x" * 121, {}, {"type": "object"})


def test_strategy_definition_validates_and_preserves_parameter_schema() -> None:
    schema = {
        "type": "object",
        "properties": {"period": {"type": "integer", "minimum": 1}},
        "additionalProperties": False,
    }
    definition = StrategyDefinition.create(
        "rsi", "RSI", {"period": 14}, schema, category="momentum"
    )

    assert definition.params_schema["properties"]["period"]["minimum"] == 1
    with pytest.raises(ValueError, match="period"):
        StrategyDefinition.create("rsi", "RSI", {"period": 0}, schema, category="momentum")


@pytest.mark.asyncio
async def test_composite_definition_resolves_exact_child_versions() -> None:
    from uuid import uuid4

    from lab.strategy.resolution import StrategyDefinitionResolver

    child_id, hold_id, composite_id = uuid4(), uuid4(), uuid4()
    schema = create_default_registry().parameter_schema("moving_average")
    version_one = StrategyDefinition(
        child_id,
        1,
        "moving_average",
        "MA",
        "trend",
        {"fast_window": 2, "slow_window": 3},
        schema,
    )
    version_two = version_one.revise({"fast_window": 1, "slow_window": 2})
    hold_strategy = StrategyDefinition(
        hold_id,
        1,
        "rsi",
        "RSI",
        "momentum",
        {"period": 14},
        create_default_registry().parameter_schema("rsi"),
    )
    composite = StrategyDefinition.create(
        "composite",
        "Pinned composite",
        {
            "children": [
                {"strategy_id": str(child_id), "version": 1},
                {"strategy_id": str(hold_id), "version": 1},
            ],
            "policy": {"type": "weighted", "weights": [1.0, 0.0]},
        },
        {"type": "object"},
        category="composite",
    )
    composite = StrategyDefinition(
        composite_id,
        1,
        composite.strategy_type,
        composite.name,
        composite.category,
        composite.parameters,
        composite.params_schema,
    )

    class Definitions:
        async def get(self, strategy_id, version):
            return {
                (child_id, 1): version_one,
                (child_id, 2): version_two,
                (hold_id, 1): hold_strategy,
                (composite_id, 1): composite,
            }[(strategy_id, version)]

    resolver = StrategyDefinitionResolver(Definitions(), create_default_registry())
    strategy = await resolver.resolve(composite_id, 1)

    assert strategy.analyze(context([1, 10, 9])) is Signal.BUY


def test_weighted_policy_rejects_boolean_numeric_inputs() -> None:
    with pytest.raises(ValueError, match="finite"):
        WeightedPolicy((True, 0.0))


def test_builtin_strategies_use_matching_precomputed_indicators() -> None:
    market = context([10, 10, 20])
    market = StrategyContext(
        market.symbol,
        market.timeframe,
        market.candles,
        indicators={
            "sma:1": 1.0,
            "sma:2": 5.0,
            "rsi:3": 50.0,
            "bollinger_bands:3:1.0:lower": 0.0,
            "bollinger_bands:3:1.0:upper": 30.0,
            "support_resistance:2:support": 0.0,
            "support_resistance:2:resistance": 25.0,
        },
    )

    assert MovingAverageStrategy(1, 2).analyze(market) is Signal.SELL
    assert RsiStrategy(period=3).analyze(market) is Signal.HOLD
    assert BollingerBandsStrategy(period=3, standard_deviations=1).analyze(market) is Signal.HOLD
    assert SupportResistanceStrategy(lookback=2).analyze(market) is Signal.HOLD


def test_weighted_score_preserves_small_residual_after_large_cancellation() -> None:
    composite = CompositeStrategy(
        (FixedStrategy(Signal.BUY), FixedStrategy(Signal.BUY), FixedStrategy(Signal.SELL)),
        WeightedPolicy((1e28, 0.3, 1e28), positive_threshold=0.2, negative_threshold=-0.2),
    )

    assert composite.analyze(context([1])) is Signal.BUY


def test_public_strategy_package_does_not_import_persistence_adapter() -> None:
    import ast
    from pathlib import Path

    init_file = Path(__file__).parents[2] / "src/lab/strategy/__init__.py"
    tree = ast.parse(init_file.read_text(encoding="utf-8"))

    assert not any(
        isinstance(node, ast.ImportFrom) and node.module == "lab.strategy.persistence"
        for node in ast.walk(tree)
    )


def test_partial_invalid_precomputed_value_returns_hold_instead_of_recomputing() -> None:
    base = context([1, 2, 3])
    market = StrategyContext(
        base.symbol,
        base.timeframe,
        base.candles,
        indicators={"sma:2": float("nan")},
    )

    assert MovingAverageStrategy(1, 2).analyze(market) is Signal.HOLD


def test_bollinger_cache_keys_distinguish_nearby_parameters() -> None:
    base = context([10, 10, 20])
    market = StrategyContext(
        base.symbol,
        base.timeframe,
        base.candles,
        indicators={
            "bollinger_bands:3:1:lower": 0.0,
            "bollinger_bands:3:1:upper": 30.0,
        },
    )

    assert (
        BollingerBandsStrategy(period=3, standard_deviations=1.0000001).analyze(market)
        is Signal.SELL
    )


def test_strategy_definition_requires_required_schema_parameters() -> None:
    schema = {
        "type": "object",
        "properties": {"period": {"type": "integer", "minimum": 1}},
        "required": ["period"],
        "additionalProperties": False,
    }

    with pytest.raises(ValueError, match="period"):
        StrategyDefinition.create("rsi", "RSI", {}, schema)


def test_strategy_definition_checks_required_fields_without_properties() -> None:
    with pytest.raises(ValueError, match="period"):
        StrategyDefinition.create(
            "custom", "Custom", {}, {"type": "object", "required": ["period"]}
        )


def test_registry_enforces_required_and_enum_schema_constraints() -> None:
    registry = create_default_registry()
    custom = type("StrategySchemaFixture", (), {"analyze": lambda self, context: Signal.HOLD})
    registry.register(
        "test.required_schema",
        lambda parameters: custom(),
        {
            "type": "object",
            "properties": {"mode": {"type": "string", "enum": ["safe", "fast"]}},
            "required": ["mode"],
            "additionalProperties": False,
        },
    )

    with pytest.raises(ValueError, match="mode"):
        registry.create("test.required_schema")
    with pytest.raises(ValueError, match="mode"):
        registry.create("test.required_schema", {"mode": "unsafe"})


def test_macd_strategy_prefix_signals_backtest_and_composite_search() -> None:
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from lab.backtest.engine import simulate
    from lab.market.models import Candle
    from lab.strategy import MacdStrategy, declared_indicators

    registry = create_default_registry()
    macd = registry.create("macd", {"fast_period": 2, "slow_period": 3, "signal_period": 2})
    assert isinstance(macd, MacdStrategy)
    specs = declared_indicators(macd)
    assert len(specs) == 1
    assert specs[0].kind == "macd"
    assert specs[0].warmup == 3

    closes_seq = [10.0, 11.0, 12.0, 15.0, 19.0, 12.0, 10.0, 9.0]
    assert macd.analyze(context(closes_seq[:3])) is Signal.HOLD
    assert macd.analyze(context(closes_seq[:4])) is Signal.BUY
    assert macd.analyze(context(closes_seq)) is Signal.SELL

    start = datetime(2026, 1, 1, tzinfo=UTC)
    history = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=idx),
            Decimal(str(price)),
            Decimal(str(price + 1)),
            Decimal(str(price - 1)),
            Decimal(str(price)),
            Decimal("10"),
            True,
        )
        for idx, price in enumerate(closes_seq)
    ]

    direct_sim = simulate(history, macd, initial_equity=1000.0, fees_bps=0.0, slippage_bps=0.0)
    assert len(direct_sim.trades) >= 1

    composite = CompositeStrategy(
        (macd, MovingAverageStrategy(fast_window=2, slow_window=3)),
        MajorityPolicy(),
    )
    comp_sim = simulate(history, composite, initial_equity=1000.0, fees_bps=0.0, slippage_bps=0.0)
    assert len(comp_sim.equity) == len(history)


def test_unknown_or_invalid_declared_indicator_is_rejected_before_evaluation() -> None:
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from lab.backtest.engine import simulate
    from lab.market.models import Candle
    from lab.strategy import IndicatorSpec

    class UnknownIndicatorStrategy:
        def indicator_specs(self) -> tuple[IndicatorSpec, ...]:
            return (IndicatorSpec("ichimoku_cloud", (("period", 9),), 9, ("ichimoku:9",)),)

        def analyze(self, context: StrategyContext) -> Signal:
            return Signal.HOLD

    class BadWarmupStrategy:
        def indicator_specs(self) -> tuple[IndicatorSpec, ...]:
            return (IndicatorSpec("sma", (("window", 5),), 1, ("sma:5",)),)

        def analyze(self, context: StrategyContext) -> Signal:
            return Signal.HOLD

    start = datetime(2026, 1, 1, tzinfo=UTC)
    history = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=idx),
            Decimal("10"),
            Decimal("11"),
            Decimal("9"),
            Decimal("10"),
            None,
            True,
        )
        for idx in range(5)
    ]

    with pytest.raises(ValueError, match="unsupported indicator"):
        simulate(
            history,
            UnknownIndicatorStrategy(),
            initial_equity=1000.0,
            fees_bps=0.0,
            slippage_bps=0.0,
        )
    with pytest.raises(ValueError, match="warmup"):
        simulate(
            history,
            BadWarmupStrategy(),
            initial_equity=1000.0,
            fees_bps=0.0,
            slippage_bps=0.0,
        )
    # Strategy declaring no indicators remains valid.
    sim = simulate(
        history,
        FixedStrategy(Signal.HOLD),
        initial_equity=1000.0,
        fees_bps=0.0,
        slippage_bps=0.0,
    )
    assert sim.trades == ()


def test_import_linter_catches_forbidden_strategy_import_and_passes_on_repo(
    tmp_path: object,
) -> None:
    import os
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    backend_dir = Path(__file__).resolve().parents[2]
    lint_imports = Path(sys.executable).with_name("lint-imports.exe")
    if not lint_imports.exists():
        lint_imports = Path(sys.executable).with_name("lint-imports")

    clean = subprocess.run(
        [str(lint_imports), "--no-cache"],
        cwd=backend_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert clean.returncode == 0, clean.stdout + clean.stderr

    work_dir = Path(str(tmp_path))
    shutil.copy2(backend_dir / "pyproject.toml", work_dir / "pyproject.toml")
    pkg = work_dir / "src" / "lab"
    (pkg / "kernel").mkdir(parents=True)
    (pkg / "strategy").mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "kernel" / "__init__.py").write_text("", encoding="utf-8")
    for mod in (
        "__init__.py",
        "domain.py",
        "builtins.py",
        "composite.py",
        "indicators.py",
        "macd.py",
        "registry.py",
        "definitions.py",
        "resolution.py",
    ):
        (pkg / "strategy" / mod).write_text("", encoding="utf-8")
    (pkg / "strategy" / "_forbidden_probe.py").write_text("import psycopg\n", encoding="utf-8")

    env = dict(os.environ)
    env["PYTHONPATH"] = str(work_dir / "src")
    broken = subprocess.run(
        [str(lint_imports), "--no-cache"],
        cwd=work_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert broken.returncode != 0
