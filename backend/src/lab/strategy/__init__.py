"""Strategy contracts, built-ins, composition, registry, and definitions."""

from lab.strategy.builtins import (
    BollingerBandsStrategy,
    MovingAverageStrategy,
    RsiStrategy,
    SupportResistanceStrategy,
)
from lab.strategy.composite import CompositeStrategy, MajorityPolicy, WeightedPolicy
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.domain import Signal, Strategy, StrategyContext
from lab.strategy.registry import StrategyRegistry, create_default_registry

__all__ = [
    "BollingerBandsStrategy",
    "CompositeStrategy",
    "MajorityPolicy",
    "MovingAverageStrategy",
    "RsiStrategy",
    "Signal",
    "Strategy",
    "StrategyContext",
    "StrategyDefinition",
    "StrategyRegistry",
    "SupportResistanceStrategy",
    "WeightedPolicy",
    "create_default_registry",
]
