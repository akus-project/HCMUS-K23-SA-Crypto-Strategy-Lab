"""Prepare durable jobs and evaluate pinned candidates using the existing engine."""

from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import islice
from uuid import UUID

from psycopg import AsyncConnection
from psycopg import Error as DatabaseError

from lab.backtest.engine import Simulation, simulate
from lab.backtest.evaluation import Metrics, evaluate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    ExperimentRepository,
    dataset_hash,
    source_revision,
)
from lab.config import database_url
from lab.leaderboard.persistence import LeaderboardRepository
from lab.market.models import Candle
from lab.market.persistence import load_history
from lab.observability import correlation_context
from lab.search.models import Job, SearchRequest
from lab.search.persistence import SearchRepository
from lab.search.random import RandomCandidateGenerator
from lab.strategy.composite import CompositeStrategy, MajorityPolicy
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.registry import create_default_registry
from lab.strategy.resolution import StrategyDefinitionResolver

logger = logging.getLogger(__name__)
_registry = create_default_registry()


async def candidate_source(
    definitions: StrategyDefinitionRepository,
    settings: SearchRequest,
) -> RandomCandidateGenerator:
    selected = [
        await definitions.get(ref.strategy_definition_id, ref.strategy_version)
        for ref in settings.strategies
    ]
    return RandomCandidateGenerator(selected, _registry, seed=settings.seed)


async def execute_job(job: Job, pool: ProcessPoolExecutor) -> None:
    with correlation_context(job_id=str(job.id)):
        try:
            async with await AsyncConnection.connect(
                database_url(), connect_timeout=2, autocommit=True
            ) as connection:
                repository = SearchRepository(connection)
                try:
                    settings, expected_hash = await repository.settings(job.run_id)
                    definitions = StrategyDefinitionRepository(connection)
                    if job.kind == "search.run":
                        source = await candidate_source(definitions, settings)
                        candidate = next(islice(source.generate(), job.ordinal, None), None)
                        await repository.prepare(job, candidate)
                    else:
                        await _backtest(repository, definitions, job, settings, expected_hash, pool)
                except ValueError as error:
                    await repository.record_failure(job, str(error))
        except (DatabaseError, OSError, RuntimeError):
            logger.exception("search_job_interrupted")


async def _backtest(
    repository: SearchRepository,
    definitions: StrategyDefinitionRepository,
    job: Job,
    settings: SearchRequest,
    expected_hash: str,
    pool: ProcessPoolExecutor,
) -> None:
    market = (settings.symbol, settings.timeframe, settings.start, settings.end)
    candles = await asyncio.to_thread(load_history, *market)
    if dataset_hash(candles) != expected_hash:
        raise ValueError("Search dataset changed after the run started")
    candidate = await repository.members(job)
    resolver = StrategyDefinitionResolver(definitions, _registry)
    children = [
        await resolver.resolve(identity, version) for identity, version in candidate.members
    ]
    strategy = CompositeStrategy(tuple(children), MajorityPolicy())
    simulation, metrics = await asyncio.get_running_loop().run_in_executor(
        pool,
        partial(_evaluate, candles, strategy, settings),
    )
    definition = StrategyDefinition.create(
        "composite",
        f"Search {job.run_id} candidate {job.ordinal}",
        {
            "children": [
                {"strategy_id": str(identity), "version": version}
                for identity, version in candidate.members
            ],
            "policy": "majority",
        },
        {},
    )
    inputs = ExperimentInput(
        *market,
        expected_hash,
        definition.strategy_id,
        definition.version,
        definition.parameters,
        settings.initial_equity,
        settings.fees_bps,
        settings.slippage_bps,
        settings.seed,
        ENGINE_VERSION,
        source_revision(),
    )

    async def persist() -> UUID:
        await definitions.add(definition)
        identity = await ExperimentRepository(repository.connection).add(
            inputs, simulation, metrics
        )
        await LeaderboardRepository(repository.connection).refresh_context(*market)
        return identity

    identity = await repository.record_success(job, metrics.total_return, persist)
    if identity is not None:
        with correlation_context(job_id=str(job.id), experiment_id=str(identity)):
            logger.info("search_candidate_completed")


def _evaluate(
    candles: list[Candle],
    strategy: CompositeStrategy,
    settings: SearchRequest,
) -> tuple[Simulation, Metrics]:
    simulation = simulate(
        candles,
        strategy,
        initial_equity=settings.initial_equity,
        fees_bps=settings.fees_bps,
        slippage_bps=settings.slippage_bps,
    )
    return simulation, evaluate(simulation, timeframe=settings.timeframe)
