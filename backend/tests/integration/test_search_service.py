from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from psycopg import AsyncConnection

from lab.backtest.engine import simulate
from lab.backtest.evaluation import evaluate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    ExperimentRepository,
    dataset_hash,
    source_revision,
)
from lab.leaderboard.persistence import LeaderboardRepository
from lab.market import Candle
from lab.search.bounds import SearchLimits
from lab.search.random import Candidate, RandomCandidateGenerator
from lab.search.service import run_search
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.resolution import StrategyDefinitionResolver


@pytest.mark.asyncio
@pytest.mark.parametrize("random_search", [True, False], ids=["seeded", "alternate"])
async def test_persisted_candidate_versions_replay_through_existing_backtest(
    random_search: bool,
) -> None:
    seed = 11
    registry = create_default_registry()
    definitions = [
        StrategyDefinition.create(
            "moving_average",
            f"MA search {uuid4()}",
            {"fast_window": 1, "slow_window": slow_window},
            registry.parameter_schema("moving_average"),
        )
        for slow_window in (2, 3)
    ]
    start = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=uuid4().int % (365 * 24 * 60))
    history = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(price),
            Decimal(price + 1),
            Decimal(price - 1),
            Decimal(price),
            None,
            True,
        )
        for index, price in enumerate((100, 110, 120, 130, 90, 80, 70, 60))
    ]
    end = history[-1].open_time
    expected_members = tuple((item.strategy_id, item.version) for item in definitions)

    class FixedCandidateSource:
        def generate(self) -> Iterator[Candidate]:
            yield Candidate(expected_members)

    tested: list[Candidate] = []
    recorded: list[UUID] = []
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = StrategyDefinitionRepository(connection)
        for definition in definitions:
            await repository.add(definition)
        persisted = [await repository.get(item.strategy_id, item.version) for item in definitions]
        resolver = StrategyDefinitionResolver(repository, registry)
        experiments = ExperimentRepository(connection)
        leaderboard = LeaderboardRepository(connection)

        async def score(candidate: Candidate) -> float:
            tested.append(candidate)
            composite = StrategyDefinition.create(
                "composite",
                f"Search composite {uuid4()}",
                {
                    "children": [
                        {"strategy_id": str(strategy_id), "version": version}
                        for strategy_id, version in candidate.members
                    ],
                    "policy": "majority",
                },
                {},
            )
            await repository.add(composite)
            strategy = await resolver.resolve(composite.strategy_id, composite.version)
            simulation = simulate(
                history, strategy, initial_equity=1000, fees_bps=0, slippage_bps=0
            )
            metrics = evaluate(simulation, timeframe="1m")
            inputs = ExperimentInput(
                "BTCUSDT",
                "1m",
                start,
                end,
                dataset_hash(history),
                composite.strategy_id,
                composite.version,
                composite.parameters,
                1000,
                0,
                0,
                seed if random_search else None,
                ENGINE_VERSION,
                source_revision(),
            )
            recorded.append(await experiments.add(inputs, simulation, metrics))
            return metrics.total_return

        generator = (
            RandomCandidateGenerator(persisted, registry, seed=seed)
            if random_search
            else FixedCandidateSource()
        )
        result = await run_search(generator, SearchLimits(max_candidates=1), score)
        await leaderboard.refresh_context("BTCUSDT", "1m", start, end)
        entries = await leaderboard.entries("BTCUSDT", "1m", start, end)

    assert result.tested == 1
    assert result.stop_reason == "max_candidates"
    assert len(tested) == 1
    assert set(tested[0].members) == set(expected_members)
    assert len(recorded) == 1
    assert [entry.experiment_id for entry in entries] == recorded
    assert result.best == entries[0].metrics.total_return
