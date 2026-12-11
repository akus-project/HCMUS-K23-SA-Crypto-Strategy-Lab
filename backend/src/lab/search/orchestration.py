"""Bounded durable steps for seeded strategy search runs."""

from __future__ import annotations

import asyncio
from concurrent.futures import Executor
from datetime import UTC, datetime
from typing import cast
from uuid import NAMESPACE_URL, UUID, uuid5

import psycopg
from psycopg import AsyncConnection
from starlette.concurrency import run_in_threadpool

from lab.backtest.engine import Simulation, simulate
from lab.backtest.evaluation import Metrics, evaluate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    ExperimentRepository,
    dataset_hash,
)
from lab.config import database_url
from lab.leaderboard.persistence import LeaderboardRepository
from lab.market.models import Candle
from lab.market.persistence import CandleRepository
from lab.search.bounds import SearchLimits, SearchProgress
from lab.search.queue import Job, PostgresJobQueue
from lab.search.random import Candidate, RandomCandidateGenerator
from lab.strategy.composite import CompositeStrategy, MajorityPolicy
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.domain import Strategy
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.registry import StrategyRegistry
from lab.strategy.resolution import StrategyDefinitionResolver


def candidate_at(
    definitions: list[StrategyDefinition],
    registry: StrategyRegistry,
    *,
    seed: int,
    index: int,
) -> Candidate | None:
    if index < 0:
        raise ValueError("candidate index must be nonnegative")
    return RandomCandidateGenerator(definitions, registry, seed=seed).at(index)


class SearchOrchestrator:
    def __init__(
        self,
        connection: AsyncConnection,
        registry: StrategyRegistry,
        *,
        backtest_executor: Executor | None = None,
    ) -> None:
        self._connection = connection
        self._queue = PostgresJobQueue(connection)
        self._registry = registry
        self._backtest_executor = backtest_executor

    async def handle_step(self, job: Job, *, worker_id: str, now: datetime | None = None) -> bool:
        if job.job_class != "search_step":
            raise ValueError("search-step handler received another job class")
        now = now or datetime.now(UTC)
        async with self._connection.transaction():
            if not await self._queue.owns_lease(job.id, worker_id=worker_id, now=now):
                return False
            cursor = await self._connection.execute(
                "SELECT state FROM search_runs WHERE id = %s FOR UPDATE", (job.run_id,)
            )
            state_row = await cursor.fetchone()
            if state_row is None:
                return await self._acknowledge_step(job, worker_id)
            if state_row[0] not in ("queued", "running"):
                return await self._acknowledge_step(job, worker_id)

            run = await self._queue.get_run(job.run_id)
            limits = cast(dict[str, object], run["limits"])
            progress = SearchProgress(
                SearchLimits(
                    max_candidates=cast(int | None, limits.get("max_candidates")),
                    max_duration_seconds=cast(float | None, limits.get("max_duration_seconds")),
                    max_no_improvement=cast(int | None, limits.get("max_no_improvement")),
                )
            )
            progress.tested = cast(int, run["tested"])
            progress.best = cast(float | None, run["best_score"])
            progress.no_improvement = cast(int, run["no_improvement"])
            started_at = cast(datetime | None, run["started_at"])
            elapsed = (now - started_at).total_seconds() if started_at is not None else 0.0
            stop_reason = progress.check(elapsed_seconds=elapsed)
            if stop_reason is not None:
                await self._connection.execute(
                    """
                    UPDATE search_runs SET state = 'completed', stop_reason = %s,
                        completed_at = %s, current_candidate_index = NULL
                    WHERE id = %s
                    """,
                    (stop_reason, now, job.run_id),
                )
                return await self._acknowledge_step(job, worker_id)

            inputs = cast(dict[str, object], run["inputs"])
            versions = cast(list[dict[str, object]], inputs["strategy_versions"])
            repository = StrategyDefinitionRepository(self._connection)
            definitions = [
                await repository.get(UUID(str(ref["strategy_id"])), cast(int, ref["version"]))
                for ref in versions
            ]
            index = cast(int, run["next_candidate_index"])
            candidate = candidate_at(
                definitions, self._registry, seed=cast(int, run["seed"]), index=index
            )
            if candidate is None:
                await self._connection.execute(
                    """
                    UPDATE search_runs SET state = 'completed', stop_reason = 'space_exhausted',
                        completed_at = %s, current_candidate_index = NULL
                    WHERE id = %s
                    """,
                    (now, job.run_id),
                )
                return await self._acknowledge_step(job, worker_id)
            await self._queue.enqueue(
                job.run_id,
                "candidate_evaluation",
                {
                    "members": [
                        {"strategy_id": str(strategy_id), "version": version}
                        for strategy_id, version in candidate.members
                    ]
                },
                candidate_index=index,
                run_after=now,
            )
            await self._connection.execute(
                """
                UPDATE search_runs SET state = 'running',
                    started_at = COALESCE(started_at, %s), current_candidate_index = %s
                WHERE id = %s
                """,
                (now, index, job.run_id),
            )
            return await self._acknowledge_step(job, worker_id)

    async def _acknowledge_step(self, job: Job, worker_id: str) -> bool:
        if not await self._queue.acknowledge(job.id, worker_id=worker_id):
            raise RuntimeError("search-step lease expired before commit")
        return True

    async def handle_candidate(self, job: Job, *, worker_id: str) -> bool:
        if job.job_class != "candidate_evaluation" or job.candidate_index is None:
            raise ValueError("candidate handler received an invalid job")
        try:
            async with self._connection.transaction():
                run = await self._queue.get_run(job.run_id)
                inputs = cast(dict[str, object], run["inputs"])
                members = cast(list[dict[str, object]], job.payload["members"])
                repository = StrategyDefinitionRepository(self._connection)
                resolver = StrategyDefinitionResolver(repository, self._registry)
                strategies = tuple(
                    [
                        await resolver.resolve(
                            UUID(str(member["strategy_id"])), cast(int, member["version"])
                        )
                        for member in members
                    ]
                )
            history = await self._load_history(inputs)
            if not history or dataset_hash(history) != str(inputs["dataset_hash"]):
                return await self._queue.fail_owned_job(
                    job.id, worker_id=worker_id, reason="dataset_changed"
                )
            evaluation = (
                asyncio.get_running_loop().run_in_executor(
                    self._backtest_executor,
                    _evaluate_candidate,
                    history,
                    strategies,
                    cast(float, inputs["initial_equity"]),
                    cast(float, inputs["fees_bps"]),
                    cast(float, inputs["slippage_bps"]),
                    str(inputs["timeframe"]),
                )
                if self._backtest_executor is not None
                else None
            )
            if evaluation is None:
                simulation, metrics = _evaluate_candidate(
                    history,
                    strategies,
                    cast(float, inputs["initial_equity"]),
                    cast(float, inputs["fees_bps"]),
                    cast(float, inputs["slippage_bps"]),
                    str(inputs["timeframe"]),
                )
            else:
                simulation, metrics = await evaluation
        except (ValueError, KeyError) as error:
            metrics = None
            failure: str | None = str(error)
            simulation = None
        else:
            failure = None

        async with self._connection.transaction():
            experiment_id: UUID | None = None
            if metrics is not None and simulation is not None:
                candidate_id = uuid5(
                    NAMESPACE_URL, f"csl-search:{job.run_id}:{job.candidate_index}"
                )
                parameters = {"children": members, "policy": "majority"}
                await StrategyDefinitionRepository(self._connection).add(
                    StrategyDefinition(
                        candidate_id,
                        1,
                        "composite",
                        f"search-{job.run_id}-{job.candidate_index}",
                        "search",
                        parameters,
                        {"type": "object"},
                    )
                )
                experiment_input = ExperimentInput(
                    symbol=str(inputs["symbol"]),
                    timeframe=str(inputs["timeframe"]),
                    dataset_start=_datetime(inputs["start"]),
                    dataset_end=_datetime(inputs["end"]),
                    dataset_hash=str(inputs["dataset_hash"]),
                    strategy_definition_id=candidate_id,
                    strategy_version=1,
                    parameters=parameters,
                    initial_equity=cast(float, inputs["initial_equity"]),
                    fees_bps=cast(float, inputs["fees_bps"]),
                    slippage_bps=cast(float, inputs["slippage_bps"]),
                    seed=cast(int, run["seed"]),
                    engine_version=str(inputs.get("engine_version", ENGINE_VERSION)),
                    code_revision=str(inputs.get("code_revision", "unknown")),
                )
                experiment_id = await ExperimentRepository(self._connection).add(
                    experiment_input, simulation, metrics
                )
                await LeaderboardRepository(self._connection).refresh_context(
                    experiment_input.symbol,
                    experiment_input.timeframe,
                    experiment_input.dataset_start,
                    experiment_input.dataset_end,
                )
            completed = await self._queue.complete_candidate(
                job.id,
                worker_id=worker_id,
                score=metrics.total_return if metrics is not None else None,
                failure=failure,
                experiment_id=experiment_id,
            )
            if not completed:
                raise RuntimeError("candidate lease expired before result commit")
        return True

    async def _load_history(self, inputs: dict[str, object]) -> list[Candle]:
        def load() -> list[Candle]:
            with psycopg.connect(database_url(), connect_timeout=2) as connection:
                return CandleRepository(connection).history(
                    str(inputs["symbol"]),
                    str(inputs["timeframe"]),
                    _datetime(inputs["start"]),
                    _datetime(inputs["end"]),
                )

        return await run_in_threadpool(load)


def _datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    raise ValueError("search date input must be a datetime")


def _evaluate_candidate(
    history: list[Candle],
    strategies: tuple[Strategy, ...],
    initial_equity: float,
    fees_bps: float,
    slippage_bps: float,
    timeframe: str,
) -> tuple[Simulation, Metrics]:
    simulation = simulate(
        history,
        CompositeStrategy(strategies, MajorityPolicy()),
        initial_equity=initial_equity,
        fees_bps=fees_bps,
        slippage_bps=slippage_bps,
    )
    return simulation, evaluate(simulation, timeframe=timeframe)
