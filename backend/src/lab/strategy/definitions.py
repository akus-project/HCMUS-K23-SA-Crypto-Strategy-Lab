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
            raise ValueError("strategy parameter object keys must be strings")
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, float) and not isfinite(value):
        raise ValueError("strategy parameters must contain only finite numbers")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ValueError(f"strategy parameters must be JSON-compatible, got {type(value).__name__}")


def thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class StrategyDefinition:
    strategy_id: UUID
    version: int
    strategy_type: str
    name: str
    category: str
    parameters: Mapping[str, Any]

    def __post_init__(self) -> None:
        if self.version < 1 or not all(
            value.strip() for value in (self.strategy_type, self.name, self.category)
        ):
            raise ValueError("version, strategy type, name, and category must be valid")
        object.__setattr__(self, "parameters", _freeze(self.parameters))

    @classmethod
    def create(
        cls, strategy_type: str, name: str, parameters: Mapping[str, Any], category: str = "custom"
    ) -> StrategyDefinition:
        return cls(uuid4(), 1, strategy_type, name, category, parameters)

    def revise(self, parameters: Mapping[str, Any]) -> StrategyDefinition:
        return StrategyDefinition(
            self.strategy_id,
            self.version + 1,
            self.strategy_type,
            self.name,
            self.category,
            parameters,
        )
