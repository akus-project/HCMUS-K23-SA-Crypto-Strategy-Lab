"""Bounded dataset/parameter indicator snapshots resolved from declared specs."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from functools import lru_cache
from statistics import fmean, pstdev
from types import MappingProxyType

from lab.market.models import Candle
from lab.strategy.domain import Strategy
from lab.strategy.indicators import IndicatorSpec, declared_indicators
from lab.strategy.macd import compute_macd_series

PriceSeries = tuple[tuple[float, float, float], ...]
IndicatorComputer = Callable[[PriceSeries, IndicatorSpec], tuple[Mapping[str, float], ...]]


def _params_map(spec: IndicatorSpec) -> dict[str, int | float]:
    return dict(spec.params)


def _require_positive_int(params: Mapping[str, int | float], name: str) -> int:
    value = params.get(name)
    if type(value) is not int or value < 1:
        raise ValueError(f"indicator parameter {name} must be a positive integer")
    return value


def _compute_sma(data: PriceSeries, spec: IndicatorSpec) -> tuple[Mapping[str, float], ...]:
    params = _params_map(spec)
    window = _require_positive_int(params, "window")
    if spec.warmup < window - 1:
        raise ValueError("sma warmup is smaller than required window")
    key = spec.output_keys[0] if spec.output_keys else f"sma:{window}"
    rows: list[Mapping[str, float]] = []
    for index in range(len(data)):
        if index + 1 >= window and index >= spec.warmup:
            rows.append({key: fmean(row[2] for row in data[index + 1 - window : index + 1])})
        else:
            rows.append({})
    return tuple(rows)


def _compute_rsi(data: PriceSeries, spec: IndicatorSpec) -> tuple[Mapping[str, float], ...]:
    params = _params_map(spec)
    period = _require_positive_int(params, "period")
    if spec.warmup < period:
        raise ValueError("rsi warmup is smaller than required period")
    key = spec.output_keys[0] if spec.output_keys else f"rsi:{period}"
    rows: list[Mapping[str, float]] = []
    for index in range(len(data)):
        if index >= period and index >= spec.warmup:
            window_data = data[index - period : index + 1]
            changes = [
                right[2] - left[2]
                for left, right in zip(window_data, window_data[1:], strict=False)
            ]
            gain = fmean(max(change, 0) for change in changes)
            loss = fmean(max(-change, 0) for change in changes)
            rsi = (
                50.0
                if gain == loss == 0
                else 100.0
                if loss == 0
                else 0.0
                if gain == 0
                else 100.0 - 100.0 / (1.0 + gain / loss)
            )
            rows.append({key: rsi})
        else:
            rows.append({})
    return tuple(rows)


def _compute_bollinger_bands(
    data: PriceSeries, spec: IndicatorSpec
) -> tuple[Mapping[str, float], ...]:
    params = _params_map(spec)
    period = _require_positive_int(params, "period")
    deviation_raw = params.get("standard_deviations")
    if (
        isinstance(deviation_raw, bool)
        or not isinstance(deviation_raw, (int, float))
        or deviation_raw <= 0
    ):
        raise ValueError("bollinger_bands standard_deviations must be positive")
    if spec.warmup < period - 1:
        raise ValueError("bollinger_bands warmup is smaller than required period")
    deviation = float(deviation_raw)
    prefix = f"bollinger_bands:{period}:{deviation}"
    lower_key = spec.output_keys[0] if len(spec.output_keys) >= 1 else f"{prefix}:lower"
    upper_key = spec.output_keys[1] if len(spec.output_keys) >= 2 else f"{prefix}:upper"
    rows: list[Mapping[str, float]] = []
    for index in range(len(data)):
        if index + 1 >= period and index >= spec.warmup:
            values = [row[2] for row in data[index + 1 - period : index + 1]]
            mean, standard_deviation = fmean(values), pstdev(values)
            rows.append(
                {
                    lower_key: mean - deviation * standard_deviation,
                    upper_key: mean + deviation * standard_deviation,
                }
            )
        else:
            rows.append({})
    return tuple(rows)


def _compute_support_resistance(
    data: PriceSeries, spec: IndicatorSpec
) -> tuple[Mapping[str, float], ...]:
    params = _params_map(spec)
    lookback = _require_positive_int(params, "lookback")
    if spec.warmup < lookback:
        raise ValueError("support_resistance warmup is smaller than required lookback")
    support_key = (
        spec.output_keys[0]
        if len(spec.output_keys) >= 1
        else f"support_resistance:{lookback}:support"
    )
    resistance_key = (
        spec.output_keys[1]
        if len(spec.output_keys) >= 2
        else f"support_resistance:{lookback}:resistance"
    )
    rows: list[Mapping[str, float]] = []
    for index in range(len(data)):
        if index >= lookback and index >= spec.warmup:
            prior = data[index - lookback : index]
            rows.append(
                {
                    support_key: min(row[1] for row in prior),
                    resistance_key: max(row[0] for row in prior),
                }
            )
        else:
            rows.append({})
    return tuple(rows)


def _compute_macd(data: PriceSeries, spec: IndicatorSpec) -> tuple[Mapping[str, float], ...]:
    params = _params_map(spec)
    fast_period = _require_positive_int(params, "fast_period")
    slow_period = _require_positive_int(params, "slow_period")
    signal_period = _require_positive_int(params, "signal_period")
    if fast_period >= slow_period:
        raise ValueError("macd fast_period must be less than slow_period")
    min_warmup = slow_period + signal_period - 2
    if spec.warmup < min_warmup:
        raise ValueError("macd warmup is smaller than required slow + signal period")
    prefix = f"macd:{fast_period}:{slow_period}:{signal_period}"
    macd_key = spec.output_keys[0] if len(spec.output_keys) >= 1 else f"{prefix}:macd"
    signal_key = spec.output_keys[1] if len(spec.output_keys) >= 2 else f"{prefix}:signal"
    series = compute_macd_series(
        [row[2] for row in data], fast_period, slow_period, signal_period
    )
    rows: list[Mapping[str, float]] = []
    for index, pair in enumerate(series):
        if pair is not None and index >= spec.warmup:
            rows.append({macd_key: pair[0], signal_key: pair[1]})
        else:
            rows.append({})
    return tuple(rows)


INDICATOR_COMPUTERS: Mapping[str, IndicatorComputer] = MappingProxyType(
    {
        "sma": _compute_sma,
        "rsi": _compute_rsi,
        "bollinger_bands": _compute_bollinger_bands,
        "support_resistance": _compute_support_resistance,
        "macd": _compute_macd,
    }
)


def validate_indicator_specs(specs: tuple[IndicatorSpec, ...]) -> None:
    """Validate all declared indicator specs before simulation or execution."""
    for spec in specs:
        computer = INDICATOR_COMPUTERS.get(spec.kind)
        if computer is None:
            raise ValueError(f"unsupported indicator: {spec.kind}")
        computer((), spec)


def indicator_snapshots(
    candles: Sequence[Candle], strategy: Strategy
) -> tuple[Mapping[str, float], ...]:
    specs = declared_indicators(strategy)
    validate_indicator_specs(specs)
    data = tuple((float(c.high), float(c.low), float(c.close)) for c in candles)
    return _build(data, specs)


@lru_cache(maxsize=32)
def _build(
    data: PriceSeries, specs: tuple[IndicatorSpec, ...]
) -> tuple[Mapping[str, float], ...]:
    merged: list[dict[str, float]] = [{} for _ in range(len(data))]
    for spec in specs:
        computer = INDICATOR_COMPUTERS.get(spec.kind)
        if computer is None:
            raise ValueError(f"unsupported indicator: {spec.kind}")
        series = computer(data, spec)
        for index, values in enumerate(series):
            merged[index].update(values)
    return tuple(MappingProxyType(row) for row in merged)
