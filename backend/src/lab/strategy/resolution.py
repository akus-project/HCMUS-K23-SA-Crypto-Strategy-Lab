"""Reconstruct strategies from immutable definitions and pinned child versions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

from lab.strategy.composite import (
    CombinationPolicy,
    CompositeStrategy,
    MajorityPolicy,
    WeightedPolicy,
)
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.domain import Strategy
from lab.strategy.registry import StrategyRegistry


class DefinitionReader(Protocol):
    async def get(self, strategy_id: UUID, version: int) -> StrategyDefinition: ...


class StrategyDefinitionResolver:
    def __init__(self, definitions: DefinitionReader, registry: StrategyRegistry) -> None:
        self._definitions = definitions
        self._registry = registry

    async def resolve(self, strategy_id: UUID, version: int) -> Strategy:
        return await self._resolve(strategy_id, version, frozenset())

    async def _resolve(
        self, strategy_id: UUID, version: int, ancestry: frozenset[tuple[UUID, int]]
    ) -> Strategy:
        key = (strategy_id, version)
        if key in ancestry:
            raise ValueError("composite strategy definitions contain a cycle")
        definition = await self._definitions.get(strategy_id, version)
        if definition.strategy_type != "composite":
            return self._registry.create(definition.strategy_type, definition.parameters)

        children = definition.parameters.get("children")
        policy_config = definition.parameters.get("policy")
        if not isinstance(children, tuple) or len(children) < 2:
            raise ValueError("composite definitions require at least two child references")
        child_strategies: list[Strategy] = []
        for child in children:
            if not isinstance(child, Mapping):
                raise ValueError("composite child references must be objects")
            try:
                child_id = UUID(str(child["strategy_id"]))
                child_version = child["version"]
            except (KeyError, ValueError) as error:
                raise ValueError("composite child reference is invalid") from error
            if type(child_version) is not int or child_version < 1:
                raise ValueError("composite child version must be a positive integer")
            child_strategies.append(await self._resolve(child_id, child_version, ancestry | {key}))

        policy: CombinationPolicy
        if policy_config == "majority":
            policy = MajorityPolicy()
        elif isinstance(policy_config, Mapping) and policy_config.get("type") == "weighted":
            try:
                weights = policy_config["weights"]
                if not isinstance(weights, tuple) or any(
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    for value in weights
                ):
                    raise ValueError("weights must be a numeric array")
                positive = policy_config.get("positive_threshold", 0.3)
                negative = policy_config.get("negative_threshold", -0.3)
                if any(
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    for value in (positive, negative)
                ):
                    raise ValueError("thresholds must be numeric")
                policy = WeightedPolicy(
                    tuple(float(value) for value in weights), float(positive), float(negative)
                )
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError("weighted composite policy is invalid") from error
        else:
            raise ValueError("composite policy must be majority or weighted")
        return CompositeStrategy(tuple(child_strategies), policy)
