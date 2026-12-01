"""Explicit startup registry for strategy factories."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from math import isfinite
from types import MappingProxyType

from lab.strategy.builtins import (
    BollingerBandsStrategy,
    MovingAverageStrategy,
    RsiStrategy,
    SupportResistanceStrategy,
)
from lab.strategy.domain import Strategy

StrategyFactory = Callable[[Mapping[str, object]], Strategy]


def _check_keys(parameters: Mapping[str, object], allowed: set[str]) -> None:
    unknown = parameters.keys() - allowed
    if unknown:
        raise ValueError(f"unknown strategy parameters: {', '.join(sorted(unknown))}")


def _integer(parameters: Mapping[str, object], name: str, default: int) -> int:
    value = parameters.get(name, default)
    if type(value) is not int:
        raise ValueError(f"{name} must be an integer")
    return value


def _number(parameters: Mapping[str, object], name: str, default: float) -> float:
    value = parameters.get(name, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _moving_average(parameters: Mapping[str, object]) -> Strategy:
    _check_keys(parameters, {"fast_window", "slow_window"})
    return MovingAverageStrategy(
        _integer(parameters, "fast_window", 9), _integer(parameters, "slow_window", 21)
    )


def _rsi(parameters: Mapping[str, object]) -> Strategy:
    _check_keys(parameters, {"period", "oversold", "overbought"})
    return RsiStrategy(
        _integer(parameters, "period", 14),
        _number(parameters, "oversold", 30.0),
        _number(parameters, "overbought", 70.0),
    )


def _bollinger_bands(parameters: Mapping[str, object]) -> Strategy:
    _check_keys(parameters, {"period", "standard_deviations"})
    return BollingerBandsStrategy(
        _integer(parameters, "period", 20), _number(parameters, "standard_deviations", 2.0)
    )


def _support_resistance(parameters: Mapping[str, object]) -> Strategy:
    _check_keys(parameters, {"lookback"})
    return SupportResistanceStrategy(_integer(parameters, "lookback", 20))


class StrategyRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, StrategyFactory] = {}

    def register(self, strategy_id: str, factory: StrategyFactory) -> None:
        key = strategy_id.strip()
        if not key:
            raise ValueError("strategy id is required")
        if key in self._factories:
            raise ValueError(f"strategy {key!r} is already registered")
        self._factories[key] = factory

    def create(self, strategy_id: str, parameters: Mapping[str, object] | None = None) -> Strategy:
        try:
            factory = self._factories[strategy_id]
        except KeyError as error:
            raise KeyError(f"strategy {strategy_id!r} is not registered") from error
        return factory(MappingProxyType(dict(parameters or {})))

    @property
    def registered_ids(self) -> tuple[str, ...]:
        return tuple(self._factories)


def create_default_registry() -> StrategyRegistry:
    registry = StrategyRegistry()
    registry.register("moving_average", _moving_average)
    registry.register("rsi", _rsi)
    registry.register("bollinger_bands", _bollinger_bands)
    registry.register("support_resistance", _support_resistance)
    return registry
