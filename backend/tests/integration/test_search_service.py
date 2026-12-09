from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from psycopg import AsyncConnection

from lab.backtest.engine import simulate
from lab.backtest.evaluation import evaluate
from lab.market import Candle
from lab.search.bounds import SearchLimits
from lab.search.random import Candidate, RandomCandidateGenerator
from lab.search.service import run_search
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.composite import CompositeStrategy, MajorityPolicy
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.resolution import StrategyDefinitionResolver


@pytest.mark.asyncio
async def test_persisted_candidate_versions_replay_through_existing_backtest() -> None:
    registry = create_default_registry()
    definitions = [
        StrategyDefinition(
            uuid4(),
            1,
            kind,
            f"{kind} search {uuid4()}",
            "test",
            parameters,
            registry.parameter_schema(kind),
        )
        for kind, parameters in (
            ("moving_average", {"fast_window": 1, "slow_window": 2}),
            ("rsi", {"period": 2}),
        )
    ]
    history = [
        Candle(
            "BTCUSDT",
            "1m",
            datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=index),
            Decimal(str(price)),
            Decimal(str(price + 1)),
            Decimal(str(price - 1)),
            Decimal(str(price)),
            None,
            True,
        )
        for index, price in enumerate((100, 110, 120, 90, 80))
    ]
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = StrategyDefinitionRepository(connection)
        for definition in definitions:
            await repository.add(definition)
        persisted = [await repository.get(item.strategy_id, item.version) for item in definitions]
        resolver = StrategyDefinitionResolver(repository, registry)
        tested: list[Candidate] = []

        async def score(candidate: Candidate) -> float:
            tested.append(candidate)
            composite = CompositeStrategy(
                tuple(
                    [
                        await resolver.resolve(strategy_id, version)
                        for strategy_id, version in candidate.members
                    ]
                ),
                MajorityPolicy(),
            )
            simulation = simulate(
                history, composite, initial_equity=1000, fees_bps=0, slippage_bps=0
            )
            return evaluate(simulation, timeframe="1m").total_return

        result = await run_search(
            RandomCandidateGenerator(persisted, registry, seed=11),
            SearchLimits(max_candidates=1),
            score,
        )
    assert result.tested == 1
    assert result.stop_reason == "max_candidates"
    assert len(tested) == 1
    assert set(tested[0].members) == {(item.strategy_id, 1) for item in definitions}
