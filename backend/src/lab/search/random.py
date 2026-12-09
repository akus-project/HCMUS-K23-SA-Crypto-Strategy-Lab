"""Seeded, lazy generation of version-pinned composite candidates."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product
from random import Random
from uuid import UUID

from lab.strategy.definitions import StrategyDefinition
from lab.strategy.registry import StrategyRegistry


@dataclass(frozen=True, slots=True)
class Candidate:
    members: tuple[tuple[UUID, int], ...]


class RandomCandidateGenerator:
    def __init__(
        self, definitions: list[StrategyDefinition], registry: StrategyRegistry, *, seed: int
    ) -> None:
        if type(seed) is not int:
            raise ValueError("search seed must be an integer")
        unique: dict[tuple[UUID, int], StrategyDefinition] = {}
        for item in definitions:
            key = (item.strategy_id, item.version)
            existing = unique.get(key)
            if existing is not None and existing != item:
                raise ValueError("candidate strategy definition has conflicting duplicate versions")
            unique[key] = item
        groups: dict[UUID, list[tuple[UUID, int]]] = {}
        for key in sorted(unique):
            groups.setdefault(key[0], []).append(key)
        if len(groups) < 2:
            raise ValueError("search requires at least two eligible strategies")
        if any(item.strategy_type not in registry.registered_ids for item in unique.values()):
            raise ValueError("candidate strategy must be registered")
        for item in unique.values():
            registry.create(item.strategy_type, item.parameters)
        self._groups = tuple(tuple(members) for members in groups.values())
        self._seed = seed

    @property
    def seed(self) -> int:
        return self._seed

    def generate(self) -> Iterator[Candidate]:
        rng = Random(self._seed)
        total = 1
        for group in self._groups:
            total *= len(group) + 1
        total -= 1 + sum(len(group) for group in self._groups)
        tested: set[Candidate] = set()
        collisions = 0
        while len(tested) < total:
            choices = tuple(rng.randrange(len(group) + 1) for group in self._groups)
            candidate = self._candidate(choices)
            if len(candidate.members) < 2 or candidate in tested:
                collisions += 1
                if collisions > 4 * len(self._groups):
                    for remaining in product(*(range(len(group) + 1) for group in self._groups)):
                        candidate = self._candidate(remaining)
                        if len(candidate.members) >= 2 and candidate not in tested:
                            tested.add(candidate)
                            yield candidate
                    return
                continue
            collisions = 0
            tested.add(candidate)
            yield candidate

    def _candidate(self, choices: tuple[int, ...]) -> Candidate:
        return Candidate(
            tuple(
                group[index - 1]
                for group, index in zip(self._groups, choices, strict=True)
                if index
            )
        )
