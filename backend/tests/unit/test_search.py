from __future__ import annotations

import asyncio
from dataclasses import replace
from uuid import uuid4

import pytest

from lab.backtest.evaluation import Metrics
from lab.strategy import StrategyDefinition, create_default_registry


def eligible_definitions() -> list[StrategyDefinition]:
    registry = create_default_registry()
    return [
        StrategyDefinition(
            uuid4(),
            1,
            kind,
            kind,
            "test",
            parameters,
            registry.parameter_schema(kind),
        )
        for kind, parameters in (
            ("moving_average", {"fast_window": 1, "slow_window": 2}),
            ("rsi", {"period": 2}),
            ("bollinger_bands", {"period": 2}),
            ("support_resistance", {"lookback": 2}),
        )
    ]


def test_random_candidates_are_seeded_unique_and_composite_only() -> None:
    from lab.search.random import RandomCandidateGenerator

    definitions = eligible_definitions()
    registry = create_default_registry()
    first_generator = RandomCandidateGenerator(definitions, registry, seed=17)
    second_generator = RandomCandidateGenerator(definitions, registry, seed=17)
    first = list(first_generator.generate())
    second = list(second_generator.generate())
    assert first == second
    indexed = [first_generator.at(index) for index in range(len(first))]
    assert indexed == first
    assert len(set(indexed)) == len(indexed)
    assert first_generator.at(len(first)) is None
    assert first_generator.seed == 17
    assert len(first) == 11
    assert len({candidate.members for candidate in first}) == len(first)
    assert {len(candidate.members) for candidate in first} == {2, 3, 4}
    assert all(
        {member[0] for member in candidate.members} <= {d.strategy_id for d in definitions}
        for candidate in first
    )
    different_seed = list(RandomCandidateGenerator(definitions, registry, seed=18).generate())
    assert len(different_seed) == len(first)
    assert set(different_seed) == set(first)
    assert different_seed != first


def test_total_return_can_improve_while_composite_score_declines() -> None:
    from lab.leaderboard.ranking import score_metrics
    from lab.search.bounds import SearchLimits, SearchProgress

    candidate_a = Metrics(0.2, 200, 0.6, 0.1, 3, 2, 1)
    candidate_b = Metrics(0.3, 300, 0.2, 0.5, 3, 2, 1)
    progress = SearchProgress(SearchLimits(max_no_improvement=1))

    assert score_metrics(candidate_a) == pytest.approx(66)
    assert score_metrics(candidate_b) == pytest.approx(36.5)
    assert score_metrics(candidate_b) < score_metrics(candidate_a)
    assert progress.observe(candidate_a.total_return, elapsed_seconds=1) is None
    assert progress.observe(candidate_b.total_return, elapsed_seconds=2) is None
    assert progress.best == pytest.approx(0.3)
    assert progress.no_improvement == 0


def test_indexed_candidate_lookup_does_not_replay_prior_candidates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lab.search.orchestration import candidate_at
    from lab.search.random import RandomCandidateGenerator

    definitions = eligible_definitions()
    registry = create_default_registry()

    def fail_if_iterated(self: RandomCandidateGenerator) -> object:
        raise AssertionError("indexed lookup must not enumerate earlier candidates")

    monkeypatch.setattr(RandomCandidateGenerator, "generate", fail_if_iterated)

    candidate = candidate_at(definitions, registry, seed=17, index=10)

    assert candidate is not None
    assert len(candidate.members) >= 2


def test_duplicate_definitions_are_not_retested_and_single_strategy_rejects() -> None:
    from lab.search.random import RandomCandidateGenerator

    definitions = eligible_definitions()
    registry = create_default_registry()
    candidates = list(
        RandomCandidateGenerator(definitions[:2] + [definitions[0]], registry, seed=5).generate()
    )
    assert len(candidates) == 1
    with pytest.raises(ValueError, match="two"):
        RandomCandidateGenerator(definitions[:1], registry, seed=5)
    alternate_parameters = definitions[0].revise({"fast_window": 2, "slow_window": 3})
    with pytest.raises(ValueError, match="two"):
        RandomCandidateGenerator([definitions[0], alternate_parameters], registry, seed=5)
    parameter_space = list(
        RandomCandidateGenerator(
            [definitions[0], alternate_parameters, definitions[1]], registry, seed=5
        ).generate()
    )
    assert len(parameter_space) == 2
    assert all(
        len({member[0] for member in candidate.members}) == 2 for candidate in parameter_space
    )
    conflicted = replace(definitions[0], parameters={"fast_window": 2, "slow_window": 3})
    with pytest.raises(ValueError, match="conflicting"):
        RandomCandidateGenerator([definitions[0], conflicted, definitions[1]], registry, seed=5)
    with pytest.raises(ValueError, match="seed"):
        RandomCandidateGenerator(definitions[:2], registry, seed=True)
    with pytest.raises(ValueError, match="registered"):
        RandomCandidateGenerator(
            [definitions[0], StrategyDefinition(uuid4(), 1, "unknown", "unknown", "test", {}, {})],
            registry,
            seed=5,
        )
    with pytest.raises(ValueError, match="at least"):
        RandomCandidateGenerator(
            [
                definitions[0],
                StrategyDefinition(uuid4(), 1, "rsi", "invalid", "test", {"period": 0}, {}),
            ],
            registry,
            seed=5,
        )


def test_each_bounded_stop_condition_has_a_reason() -> None:
    from lab.search.bounds import SearchLimits, SearchProgress

    with pytest.raises(ValueError, match="stop condition"):
        SearchLimits()
    with pytest.raises(ValueError, match="positive"):
        SearchLimits(max_candidates=0)

    count = SearchProgress(SearchLimits(max_candidates=2))
    assert count.observe(10, elapsed_seconds=1) is None
    assert count.observe(11, elapsed_seconds=2) == "max_candidates"
    duration = SearchProgress(SearchLimits(max_duration_seconds=3))
    assert duration.check(elapsed_seconds=3) == "max_duration"
    assert duration.tested == 0
    stale = SearchProgress(SearchLimits(max_no_improvement=2))
    assert stale.observe(10, elapsed_seconds=0) is None
    assert stale.observe(9, elapsed_seconds=1) is None
    assert stale.observe(10, elapsed_seconds=2) == "no_improvement"


@pytest.mark.asyncio
async def test_search_service_runs_seeded_candidates_with_a_bounded_result() -> None:
    from lab.search.bounds import SearchLimits
    from lab.search.random import RandomCandidateGenerator
    from lab.search.service import run_search

    seen: list[object] = []

    async def evaluate(candidate: object) -> float:
        seen.append(candidate)
        return float(len(seen))

    generator = RandomCandidateGenerator(eligible_definitions(), create_default_registry(), seed=7)
    result = await run_search(
        generator, SearchLimits(max_candidates=2), evaluate, clock=lambda: 0.0
    )
    assert result.tested == 2
    assert result.stop_reason == "max_candidates"
    assert result.best == 2.0
    assert len(set(seen)) == 2


@pytest.mark.asyncio
async def test_search_service_does_not_evaluate_repeated_candidates() -> None:
    from lab.search.bounds import SearchLimits
    from lab.search.random import Candidate, RandomCandidateGenerator
    from lab.search.service import run_search

    candidate: Candidate = next(
        RandomCandidateGenerator(
            eligible_definitions(), create_default_registry(), seed=3
        ).generate()
    )

    class RepeatingGenerator:
        def generate(self) -> list[Candidate]:
            return [candidate, candidate]

    seen: list[Candidate] = []

    async def evaluate(item: Candidate) -> float:
        seen.append(item)
        return 1

    outcome = await run_search(
        RepeatingGenerator(), SearchLimits(max_candidates=2), evaluate, clock=lambda: 0.0
    )
    assert seen == [candidate]
    assert outcome.tested == 1
    assert outcome.stop_reason == "space_exhausted"


@pytest.mark.asyncio
async def test_search_checks_time_limit_while_skipping_duplicates() -> None:
    from collections.abc import Iterator

    from lab.search.bounds import SearchLimits
    from lab.search.random import Candidate
    from lab.search.service import run_search

    candidate = Candidate(tuple((item.strategy_id, 1) for item in eligible_definitions()[:2]))

    class RepeatingSource:
        def generate(self) -> Iterator[Candidate]:
            yield candidate
            yield candidate

    times = iter((0.0, 0.0, 0.0, 0.0, 2.0))

    async def evaluate(item: Candidate) -> float:
        return 1.0

    outcome = await run_search(
        RepeatingSource(),
        SearchLimits(max_duration_seconds=1),
        evaluate,
        clock=lambda: next(times),
    )
    assert outcome.tested == 1
    assert outcome.stop_reason == "max_duration"


@pytest.mark.asyncio
async def test_search_counts_candidate_that_finishes_at_the_duration_boundary() -> None:
    from lab.search.bounds import SearchLimits
    from lab.search.random import RandomCandidateGenerator
    from lab.search.service import run_search

    times = iter((0.0, 0.0, 0.0, 2.0))

    async def evaluate(candidate: object) -> float:
        return 5.0

    result = await run_search(
        RandomCandidateGenerator(eligible_definitions(), create_default_registry(), seed=4),
        SearchLimits(max_duration_seconds=1),
        evaluate,
        clock=lambda: next(times),
    )
    assert result.tested == 1
    assert result.best == 5.0
    assert result.stop_reason == "max_duration"


@pytest.mark.asyncio
async def test_search_duration_limit_cancels_a_slow_candidate() -> None:
    from lab.search.bounds import SearchLimits
    from lab.search.random import RandomCandidateGenerator
    from lab.search.service import run_search

    cancelled = False

    async def evaluate(candidate: object) -> float:
        nonlocal cancelled
        try:
            await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            cancelled = True
            raise
        return 1.0

    result = await run_search(
        RandomCandidateGenerator(eligible_definitions(), create_default_registry(), seed=10),
        SearchLimits(max_duration_seconds=0.05),
        evaluate,
    )
    assert cancelled
    assert result.tested == 1
    assert result.stop_reason == "max_duration"


@pytest.mark.asyncio
async def test_search_service_stops_after_consecutive_non_improving_candidates() -> None:
    from lab.search.bounds import SearchLimits
    from lab.search.random import RandomCandidateGenerator
    from lab.search.service import run_search

    scores = iter((5.0, 5.0, 4.0, 9.0))

    async def evaluate(candidate: object) -> float:
        return next(scores)

    result = await run_search(
        RandomCandidateGenerator(eligible_definitions(), create_default_registry(), seed=12),
        SearchLimits(max_no_improvement=2),
        evaluate,
        clock=lambda: 0.0,
    )
    assert result.tested == 3
    assert result.best == 5.0
    assert result.stop_reason == "no_improvement"
