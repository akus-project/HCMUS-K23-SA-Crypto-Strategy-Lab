"""Immutable, JSON-compatible strategy definitions with explicit revisions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any
from uuid import UUID, uuid4


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("strategy definition object keys must be strings")
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, float) and not isfinite(value):
        raise ValueError("strategy definition values must contain only finite numbers")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ValueError(
        f"strategy definition values must be JSON-compatible, got {type(value).__name__}"
    )


def thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value


def _validate_parameters(parameters: Mapping[str, Any], schema: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping):
        raise ValueError("strategy parameters must be an object")
    required = schema.get("required", ())
    missing = set(required) - parameters.keys()
    if missing:
        raise ValueError(f"missing required strategy parameters: {', '.join(sorted(missing))}")
    properties = schema.get("properties")
    if properties is None:
        return
    if not isinstance(properties, Mapping):
        raise ValueError("parameter schema properties must be an object")
    if schema.get("additionalProperties") is False:
        unknown = parameters.keys() - properties.keys()
        if unknown:
            raise ValueError(f"unknown strategy parameters: {', '.join(sorted(unknown))}")
    for name, value in parameters.items():
        rule = properties.get(name)
        if rule is None:
            continue
        expected = rule.get("type")
        valid = (
            type(value) is int
            if expected == "integer"
            else isinstance(value, (int, float)) and not isinstance(value, bool)
            if expected == "number"
            else isinstance(value, str)
            if expected == "string"
            else type(value) is bool
            if expected == "boolean"
            else None
        )
        if valid is False or (expected == "number" and not isfinite(value)):
            raise ValueError(f"parameter {name} must be {expected}")
        if valid is None:
            raise ValueError(f"unsupported parameter schema type for {name}")
        if "minimum" in rule and value < rule["minimum"]:
            raise ValueError(f"parameter {name} is below its minimum")
        if "maximum" in rule and value > rule["maximum"]:
            raise ValueError(f"parameter {name} is above its maximum")
        if "enum" in rule and value not in rule["enum"]:
            raise ValueError(f"parameter {name} is not an allowed value")


@dataclass(frozen=True, slots=True)
class StrategyDefinition:
    strategy_id: UUID
    version: int
    strategy_type: str
    name: str
    category: str
    parameters: Mapping[str, Any]
    params_schema: Mapping[str, Any]

    def __post_init__(self) -> None:
        if type(self.version) is not int or self.version < 1:
            raise ValueError("strategy version must be a positive integer")
        for field_name, value, limit in (
            ("strategy type", self.strategy_type, 64),
            ("name", self.name, 120),
            ("category", self.category, 64),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} is required")
            if len(value) > limit:
                raise ValueError(f"{field_name} must be at most {limit} characters")
        if not isinstance(self.parameters, Mapping):
            raise ValueError("strategy parameters must be an object")
        schema = self.params_schema
        if not isinstance(schema, Mapping) or schema.get("type", "object") != "object":
            raise ValueError("strategy parameter schema must be an object schema")
        frozen_schema = _freeze(schema)
        frozen_parameters = _freeze(self.parameters)
        _validate_parameters(frozen_parameters, frozen_schema)
        object.__setattr__(self, "parameters", frozen_parameters)
        object.__setattr__(self, "params_schema", frozen_schema)

    @classmethod
    def create(
        cls,
        strategy_type: str,
        name: str,
        parameters: Mapping[str, Any],
        params_schema: Mapping[str, Any],
        category: str = "custom",
    ) -> StrategyDefinition:
        return cls(uuid4(), 1, strategy_type, name, category, parameters, params_schema)

    def revise(self, parameters: Mapping[str, Any]) -> StrategyDefinition:
        return StrategyDefinition(
            self.strategy_id,
            self.version + 1,
            self.strategy_type,
            self.name,
            self.category,
            parameters,
            self.params_schema,
        )
