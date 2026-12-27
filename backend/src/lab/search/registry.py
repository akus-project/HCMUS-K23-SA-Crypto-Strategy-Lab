"""Versioned registry for deterministic indexed candidate sources."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from math import prod
from typing import Protocol
from uuid import UUID

from lab.search.random import Candidate, RandomCandidateGenerator
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.registry import StrategyRegistry


class IndexedCandidateSource(Protocol):
    @property
    def algorithm_id(self) -> str: ...

    @property
    def algorithm_version(self) -> str: ...

    @property
    def cursor_format(self) -> str: ...

    def at(self, index: int) -> Candidate | None: ...

    def generate(self) -> Iterator[Candidate]: ...


def _prepare_groups(
    definitions: list[StrategyDefinition], registry: StrategyRegistry, *, seed: int
) -> tuple[tuple[tuple[UUID, int], ...], ...]:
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
    return tuple(tuple(members) for members in groups.values())


class RandomIndexedCandidateSource:
    algorithm_id = "random_composite"
    algorithm_version = "1"
    cursor_format = "index:v1"

    def __init__(
        self, definitions: list[StrategyDefinition], registry: StrategyRegistry, *, seed: int
    ) -> None:
        self._inner = RandomCandidateGenerator(definitions, registry, seed=seed)

    def at(self, index: int) -> Candidate | None:
        return self._inner.at(index)

    def generate(self) -> Iterator[Candidate]:
        return self._inner.generate()


class LexicographicCandidateGenerator:
    """Deterministic lexicographic indexed candidate generator."""

    algorithm_id = "lexicographic_composite"
    algorithm_version = "1"
    cursor_format = "index:v1"

    def __init__(
        self, definitions: list[StrategyDefinition], registry: StrategyRegistry, *, seed: int
    ) -> None:
        self._groups = _prepare_groups(definitions, registry, seed=seed)
        self._seed = seed
        self._candidate_count = (
            prod(len(group) + 1 for group in self._groups)
            - 1
            - sum(len(group) for group in self._groups)
        )

    def at(self, index: int) -> Candidate | None:
        if index < 0:
            raise ValueError("candidate index must be nonnegative")
        if index >= self._candidate_count:
            return None

        rank = index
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


CandidateSourceFactory = Callable[
    [list[StrategyDefinition], StrategyRegistry, int], IndexedCandidateSource
]


class CandidateSourceRegistry:
    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], tuple[str, CandidateSourceFactory]] = {}

    def register(
        self,
        algorithm_id: str,
        algorithm_version: str,
        cursor_format: str,
        factory: CandidateSourceFactory,
    ) -> None:
        key = (algorithm_id.strip(), algorithm_version.strip())
        if not key[0] or not key[1] or not cursor_format.strip():
            raise ValueError("algorithm_id, algorithm_version, and cursor_format are required")
        if key in self._entries:
            raise ValueError(f"candidate source {key[0]}@{key[1]} is already registered")
        self._entries[key] = (cursor_format, factory)

    def resolve(
        self,
        algorithm_id: str,
        algorithm_version: str,
        definitions: list[StrategyDefinition],
        strategy_registry: StrategyRegistry,
        *,
        seed: int,
        cursor_format: str | None = None,
    ) -> IndexedCandidateSource:
        key = (algorithm_id, algorithm_version)
        entry = self._entries.get(key)
        if entry is None:
            raise ValueError(
                f"incompatible candidate source: {algorithm_id}@{algorithm_version}"
            )
        expected_cursor_format, factory = entry
        if cursor_format is not None and cursor_format != expected_cursor_format:
            raise ValueError(
                f"incompatible cursor format: expected {expected_cursor_format!r}, "
                f"got {cursor_format!r}"
            )
        return factory(definitions, strategy_registry, seed)


def create_default_candidate_registry() -> CandidateSourceRegistry:
    registry = CandidateSourceRegistry()
    registry.register(
        RandomIndexedCandidateSource.algorithm_id,
        RandomIndexedCandidateSource.algorithm_version,
        RandomIndexedCandidateSource.cursor_format,
        lambda definitions, strategy_registry, seed: RandomIndexedCandidateSource(
            definitions, strategy_registry, seed=seed
        ),
    )
    registry.register(
        LexicographicCandidateGenerator.algorithm_id,
        LexicographicCandidateGenerator.algorithm_version,
        LexicographicCandidateGenerator.cursor_format,
        lambda definitions, strategy_registry, seed: LexicographicCandidateGenerator(
            definitions, strategy_registry, seed=seed
        ),
    )
    return registry
