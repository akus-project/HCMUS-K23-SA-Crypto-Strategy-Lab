"""Explicit startup registry for strategy factories and parameter schemas."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from math import isfinite
from types import MappingProxyType
from typing import Any

from lab.strategy.builtins import (
    BollingerBandsStrategy,
    MovingAverageStrategy,
    RsiStrategy,
    SupportResistanceStrategy,
)
from lab.strategy.domain import Strategy
from lab.strategy.macd import MacdStrategy

StrategyFactory = Callable[[Mapping[str, object]], Strategy]
StrategySchema = Mapping[str, Any]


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


def _macd(parameters: Mapping[str, object]) -> Strategy:
    _check_keys(parameters, {"fast_period", "slow_period", "signal_period"})
    return MacdStrategy(
        _integer(parameters, "fast_period", 12),
        _integer(parameters, "slow_period", 26),
        _integer(parameters, "signal_period", 9),
    )


def _freeze_schema(schema: StrategySchema) -> Mapping[str, Any]:
    properties = schema.get("properties", {})
    if not isinstance(properties, Mapping):
        raise ValueError("parameter schema properties must be an object")
    return MappingProxyType(
        {
            "type": "object",
            "additionalProperties": False,
            "properties": MappingProxyType(
                {
                    key: MappingProxyType(
                        {
                            **dict(value),
                            **(
                                {"enum": tuple(value["enum"])}
                                if isinstance(value.get("enum"), list)
                                else {}
                            ),
                        }
                    )
                    for key, value in properties.items()
                }
            ),
            "required": tuple(schema.get("required", ())),
        }
    )


def _validate(parameters: Mapping[str, object], schema: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping):
        raise ValueError("strategy parameters must be an object")
    properties = schema["properties"]
    required = schema["required"]
    missing = set(required) - parameters.keys()
    if missing:
        raise ValueError(f"missing required strategy parameters: {', '.join(sorted(missing))}")
    _check_keys(parameters, set(properties))
    for name, value in parameters.items():
        rule = properties[name]
        expected = rule["type"]
        valid = (
            type(value) is int
            if expected == "integer"
            else isinstance(value, (int, float)) and not isinstance(value, bool)
            if expected == "number"
            else isinstance(value, str)
            if expected == "string"
            else type(value) is bool
            if expected == "boolean"
            else False
        )
        if not valid or (
            expected == "number" and isinstance(value, (int, float)) and not isfinite(value)
        ):
            article = "an" if expected[0] in "aeiou" else "a"
            raise ValueError(f"{name} must be {article} {expected}")
        if "minimum" in rule and value < rule["minimum"]:
            raise ValueError(f"{name} must be at least {rule['minimum']}")
        if "maximum" in rule and value > rule["maximum"]:
            raise ValueError(f"{name} must be at most {rule['maximum']}")
        if "enum" in rule and value not in rule["enum"]:
            raise ValueError(f"{name} must be one of {rule['enum']}")


class StrategyRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, StrategyFactory] = {}
        self._schemas: dict[str, Mapping[str, Any]] = {}

    def register(
        self,
        strategy_id: str,
        factory: StrategyFactory,
        parameter_schema: StrategySchema | None = None,
    ) -> None:
        key = strategy_id.strip()
        if not key:
            raise ValueError("strategy id is required")
        if key in self._factories:
            raise ValueError(f"strategy {key!r} is already registered")
        self._factories[key] = factory
        self._schemas[key] = _freeze_schema(parameter_schema or {})

    def create(self, strategy_id: str, parameters: Mapping[str, object] | None = None) -> Strategy:
        try:
            factory = self._factories[strategy_id]
            schema = self._schemas[strategy_id]
        except KeyError as error:
            raise KeyError(f"strategy {strategy_id!r} is not registered") from error
        values = dict(parameters or {})
        _validate(values, schema)
        return factory(MappingProxyType(values))

    def parameter_schema(self, strategy_id: str) -> Mapping[str, Any]:
        try:
            return self._schemas[strategy_id]
        except KeyError as error:
            raise KeyError(f"strategy {strategy_id!r} is not registered") from error

    @property
    def registered_ids(self) -> tuple[str, ...]:
        return tuple(self._factories)


def _schema(properties: dict[str, dict[str, object]]) -> StrategySchema:
    return {"type": "object", "properties": properties}


def create_default_registry() -> StrategyRegistry:
    registry = StrategyRegistry()
    registry.register(
        "moving_average",
        _moving_average,
        _schema(
            {
                "fast_window": {"type": "integer", "minimum": 1},
                "slow_window": {"type": "integer", "minimum": 2},
            }
        ),
    )
    registry.register(
        "rsi",
        _rsi,
        _schema(
            {
                "period": {"type": "integer", "minimum": 1},
                "oversold": {"type": "number", "minimum": 0, "maximum": 100},
                "overbought": {"type": "number", "minimum": 0, "maximum": 100},
            }
        ),
    )
    registry.register(
        "bollinger_bands",
        _bollinger_bands,
        _schema(
            {
                "period": {"type": "integer", "minimum": 1},
                "standard_deviations": {"type": "number", "minimum": 0.0000001},
            }
        ),
    )
    registry.register(
        "support_resistance",
        _support_resistance,
        _schema(
            {
                "lookback": {"type": "integer", "minimum": 1},
            }
        ),
    )
    registry.register(
        "macd",
        _macd,
        _schema(
            {
                "fast_period": {"type": "integer", "minimum": 1},
                "slow_period": {"type": "integer", "minimum": 2},
                "signal_period": {"type": "integer", "minimum": 1},
            }
        ),
    )
    return registry
