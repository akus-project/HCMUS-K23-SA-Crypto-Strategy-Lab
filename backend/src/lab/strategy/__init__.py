"""Strategy contracts, built-ins, composition, registry, and definitions."""

from lab.strategy.builtins import (
    BollingerBandsStrategy,
    MovingAverageStrategy,
    RsiStrategy,
    SupportResistanceStrategy,
)
from lab.strategy.composite import CompositeStrategy, MajorityPolicy, WeightedPolicy
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.domain import SentimentInput, Signal, Strategy, StrategyContext
from lab.strategy.indicators import IndicatorSpec, declared_indicators
from lab.strategy.macd import MacdStrategy
from lab.strategy.registry import StrategyRegistry, create_default_registry
from lab.strategy.resolution import StrategyDefinitionResolver

__all__ = [
    "BollingerBandsStrategy",
    "CompositeStrategy",
    "IndicatorSpec",
    "MacdStrategy",
    "MajorityPolicy",
    "MovingAverageStrategy",
    "RsiStrategy",
    "SentimentInput",
    "Signal",
    "Strategy",
    "StrategyContext",
    "StrategyDefinition",
    "StrategyDefinitionResolver",
    "StrategyRegistry",
    "SupportResistanceStrategy",
    "WeightedPolicy",
    "create_default_registry",
    "declared_indicators",
]
