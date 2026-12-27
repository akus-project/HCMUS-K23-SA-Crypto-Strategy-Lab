"""Declared indicator specifications for pure strategy contracts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

from lab.strategy.composite import CompositeStrategy
from lab.strategy.domain import Strategy


@dataclass(frozen=True, slots=True)
class IndicatorSpec:
    kind: str
    params: tuple[tuple[str, int | float], ...]
    warmup: int
    output_keys: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or not self.kind.strip():
            raise ValueError("indicator kind is required")
        if type(self.warmup) is not int or self.warmup < 0:
            raise ValueError("indicator warmup must be a nonnegative integer")
        if not self.output_keys or any(
            not isinstance(key, str) or not key.strip() for key in self.output_keys
        ):
            raise ValueError("indicator output_keys must be non-empty strings")
        seen_params: set[str] = set()
        for name, value in self.params:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("indicator parameter name must be a non-empty string")
            if name in seen_params:
                raise ValueError(f"duplicate indicator parameter: {name}")
            seen_params.add(name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
            ):
                raise ValueError(f"indicator parameter {name} must be a finite number")


def declared_indicators(strategy: Strategy) -> tuple[IndicatorSpec, ...]:
    """Collect validated indicator specs declared by a strategy or composite."""
    if isinstance(strategy, CompositeStrategy):
        collected: list[IndicatorSpec] = []
        for child in strategy.strategies:
            collected.extend(declared_indicators(child))
        return tuple(dict.fromkeys(collected))
    spec_provider: Callable[[], tuple[IndicatorSpec, ...]] | None = getattr(
        strategy, "indicator_specs", None
    )
    if spec_provider is None:
        return ()
    specs = tuple(spec_provider())
    for spec in specs:
        if not isinstance(spec, IndicatorSpec):
            raise ValueError("strategy indicator_specs must return IndicatorSpec instances")
    return specs
