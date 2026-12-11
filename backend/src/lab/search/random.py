"""Seeded, lazy generation of version-pinned composite candidates."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from math import gcd, prod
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
        self._candidate_count = (
            prod(len(group) + 1 for group in self._groups)
            - 1
            - sum(len(group) for group in self._groups)
        )
        rng = Random(seed)
        self._offset = rng.randrange(self._candidate_count)
        step = rng.randrange(1, self._candidate_count + 1)
        for _ in range(16):
            if gcd(step, self._candidate_count) == 1:
                break
            step = step + 1 if step < self._candidate_count else 1
        else:
            step = 1
        self._step = step

    @property
    def seed(self) -> int:
        return self._seed

    def at(self, index: int) -> Candidate | None:
        """Return a seed-ordered candidate by index without replaying prior candidates."""
        if index < 0:
            raise ValueError("candidate index must be nonnegative")
        if index >= self._candidate_count:
            return None

        rank = (self._offset + index * self._step) % self._candidate_count
        suffix_counts = [[0, 0, 1] for _ in range(len(self._groups) + 1)]
        for group_index in range(len(self._groups) - 1, -1, -1):
            group_size = len(self._groups[group_index])
            for selected in range(3):
                suffix_counts[group_index][selected] = (
                    suffix_counts[group_index + 1][selected]
                    + group_size * suffix_counts[group_index + 1][min(2, selected + 1)]
                )

        selected = 0
        members: list[tuple[UUID, int]] = []
        for group_index, group in enumerate(self._groups):
            absent_count = suffix_counts[group_index + 1][selected]
            if rank < absent_count:
                continue
            rank -= absent_count
            completion_count = suffix_counts[group_index + 1][min(2, selected + 1)]
            choice, rank = divmod(rank, completion_count)
            members.append(group[choice])
            selected = min(2, selected + 1)
        return Candidate(tuple(members))

    def generate(self) -> Iterator[Candidate]:
        for index in range(self._candidate_count):
            candidate = self.at(index)
            if candidate is not None:
                yield candidate

    def _candidate(self, choices: tuple[int, ...]) -> Candidate:
        return Candidate(
            tuple(
                group[index - 1]
                for group, index in zip(self._groups, choices, strict=True)
                if index
            )
        )
