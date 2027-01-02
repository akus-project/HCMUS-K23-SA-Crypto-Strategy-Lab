"""Bounded durable steps for seeded strategy search runs."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from concurrent.futures import Executor
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import cast
from uuid import NAMESPACE_URL, UUID, uuid5

import psycopg
from psycopg import AsyncConnection
from starlette.concurrency import run_in_threadpool

from lab.backtest.engine import Simulation, Trade, simulate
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
from lab.market.persistence import CandleRepository
from lab.news.persistence import SentimentRepository
from lab.news.strategy import (
    AsOfSentimentSource,
    build_sentiment_provenance,
    strategy_uses_sentiment,
)
from lab.search.bounds import SearchLimits, SearchProgress
from lab.search.queue import Job, PostgresJobQueue
from lab.search.random import Candidate
from lab.search.registry import CandidateSourceRegistry, create_default_candidate_registry
from lab.search.result_events import ResultEventRepository
from lab.strategy.composite import CompositeStrategy, MajorityPolicy
from lab.strategy.definitions import StrategyDefinition
from lab.strategy.domain import SentimentInput, Strategy
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.registry import StrategyRegistry
from lab.strategy.resolution import StrategyDefinitionResolver
from lab.worker_health import WorkerHealth

logger = logging.getLogger("lab.search.orchestration")


def candidate_at(
    definitions: list[StrategyDefinition],
    registry: StrategyRegistry,
    *,
    seed: int,
    index: int,
) -> Candidate | None:
    if index < 0:
        raise ValueError("candidate index must be nonnegative")
    return (
        create_default_candidate_registry()
        .resolve("random_composite", "1", definitions, registry, seed=seed)
        .at(index)
    )


def _resolve_run_source_identity(inputs: Mapping[str, object]) -> tuple[str, str, str | None, bool]:
    has_algo = "algorithm_id" in inputs or "algorithm_version" in inputs
    if not has_algo:
        return "random_composite", "1", None, False
    algorithm_id = inputs.get("algorithm_id")
    algorithm_version = inputs.get("algorithm_version")
    cursor_format = inputs.get("cursor_format")
    if not isinstance(algorithm_id, str) or not algorithm_id.strip():
        raise ValueError("versioned search run requires algorithm_id")
    if not isinstance(algorithm_version, str) or not algorithm_version.strip():
        raise ValueError("versioned search run requires algorithm_version")
    if cursor_format is not None and (
        not isinstance(cursor_format, str) or not cursor_format.strip()
    ):
        raise ValueError("cursor_format must be a non-empty string")
    return algorithm_id, algorithm_version, cursor_format, True


class SearchOrchestrator:
    def __init__(
        self,
        connection: AsyncConnection,
        registry: StrategyRegistry,
        *,
        backtest_executor: Executor | None = None,
        health: WorkerHealth | None = None,
        candidate_registry: CandidateSourceRegistry | None = None,
    ) -> None:
        self._connection = connection
        self._queue = PostgresJobQueue(connection)
        self._registry = registry
        self._backtest_executor = backtest_executor
        self._health = health
        self._code_revision = source_revision()
        self._candidate_registry = candidate_registry or create_default_candidate_registry()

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
            if run.get("parallel_window") is not None:
                await self._accept_parallel(job.run_id, now)
                run = await self._queue.get_run(job.run_id)
                if run["state"] not in ("queued", "running"):
                    return await self._acknowledge_step(job, worker_id)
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
            stop_reason = progress.check(elapsed_seconds=_elapsed_seconds(run, now))
            if stop_reason is not None:
                await self._connection.execute(
                    """
                    UPDATE search_runs SET state = 'completed', stop_reason = %s,
                        completed_at = %s, current_candidate_index = NULL, active_since = NULL
                    WHERE id = %s
                    """,
                    (stop_reason, now, job.run_id),
                )
                return await self._acknowledge_step(job, worker_id)

            inputs = cast(dict[str, object], run["inputs"])
            versions = cast(list[dict[str, object]], inputs["strategy_versions"])
            repository = StrategyDefinitionRepository(
                self._connection, owner_id=cast(str, run["owner_id"])
            )
            index = cast(int, run["next_candidate_index"])
            try:
                algorithm_id, algorithm_version, cursor_format, _ = _resolve_run_source_identity(
                    inputs
                )
                definitions = [
                    await repository.get(UUID(str(ref["strategy_id"])), cast(int, ref["version"]))
                    for ref in versions
                ]
                source = self._candidate_registry.resolve(
                    algorithm_id,
                    algorithm_version,
                    definitions,
                    self._registry,
                    seed=cast(int, run["seed"]),
                    cursor_format=cursor_format,
                )
                if run["parallel_window"] is not None:
                    reserved = cast(int, run["next_reserved_index"])
                    window = cast(int, run["parallel_window"])
                    max_candidates = cast(int | None, limits.get("max_candidates"))
                    exhausted = False
                    while reserved - index < window and (
                        max_candidates is None or reserved < max_candidates
                    ):
                        candidate = source.at(reserved)
                        if candidate is None:
                            exhausted = True
                            break
                        await self._queue.enqueue(
                            job.run_id,
                            "candidate_evaluation",
                            {
                                "members": [
                                    {"strategy_id": str(strategy_id), "version": version}
                                    for strategy_id, version in candidate.members
                                ]
                            },
                            candidate_index=reserved,
                            run_after=now,
                        )
                        reserved += 1
                    if exhausted and reserved == index:
                        await self._connection.execute(
                            """
                            UPDATE search_runs SET state = 'completed',
                                stop_reason = 'space_exhausted',
                                stop_before_index = %s, completed_at = %s,
                                current_candidate_index = NULL, active_since = NULL
                            WHERE id = %s
                            """,
                            (index, now, job.run_id),
                        )
                        return await self._acknowledge_step(job, worker_id)
                    await self._connection.execute(
                        """
                        UPDATE search_runs SET state = 'running',
                            started_at = COALESCE(started_at, %s),
                            active_since = COALESCE(active_since, %s),
                            next_reserved_index = %s,
                            current_candidate_index = %s
                        WHERE id = %s
                        """,
                        (
                            now,
                            now,
                            reserved,
                            index if reserved > index else None,
                            job.run_id,
                        ),
                    )
                    return await self._acknowledge_step(job, worker_id)
                candidate = source.at(index)
            except ValueError as error:
                reason = str(error)[:2000]
                await self._connection.execute(
                    """
                    UPDATE search_runs SET state = 'failed', stop_reason = 'incompatible_identity',
                        completed_at = %s, current_candidate_index = NULL, active_since = NULL
                    WHERE id = %s AND state NOT IN ('completed', 'failed')
                    """,
                    (now, job.run_id),
                )
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'failed', lock_owner = NULL, lease_expires_at = NULL,
                        last_error = %s, completed_at = %s
                    WHERE id = %s
                    """,
                    (reason, now, job.id),
                )
                return True
            if candidate is None:
                await self._connection.execute(
                    """
                    UPDATE search_runs SET state = 'completed', stop_reason = 'space_exhausted',
                        completed_at = %s, current_candidate_index = NULL, active_since = NULL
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
                    started_at = COALESCE(started_at, %s),
                    active_since = COALESCE(active_since, %s), current_candidate_index = %s
                WHERE id = %s
                """,
                (now, now, index, job.run_id),
            )
            return await self._acknowledge_step(job, worker_id)

    async def _acknowledge_step(self, job: Job, worker_id: str) -> bool:
        if not await self._queue.acknowledge(job.id, worker_id=worker_id):
            raise RuntimeError("search-step lease expired before commit")
        return True

    async def handle_candidate(
        self, job: Job, *, worker_id: str, now: datetime | None = None
    ) -> bool:
        if job.job_class != "candidate_evaluation" or job.candidate_index is None:
            raise ValueError("candidate handler received an invalid job")
        async with self._connection.transaction():
            if not await self._queue.owns_lease(job.id, worker_id=worker_id, now=now):
                return False
            run = await self._queue.get_run(job.run_id)

        loop = asyncio.get_running_loop()
        limits = cast(dict[str, object], run["limits"])
        duration = cast(float | None, limits.get("max_duration_seconds"))
        deadline = None
        if duration is not None:
            remaining = duration - _elapsed_seconds(run, now or datetime.now(UTC))
            if remaining <= 0:
                return await self._stop_at_deadline(job, worker_id=worker_id, now=now)
            deadline = loop.time() + remaining

        inputs = cast(dict[str, object], run["inputs"])
        members = cast(list[dict[str, object]], job.payload["members"])
        timeout = asyncio.timeout_at(deadline)
        evaluation: asyncio.Future[tuple[Simulation, Metrics]] | None = None
        compute_started: float | None = None
        try:
            async with timeout:
                async with self._connection.transaction():
                    repository = StrategyDefinitionRepository(
                        self._connection, owner_id=cast(str, run["owner_id"])
                    )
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
                sentiment_source = None
                if any(strategy_uses_sentiment(strategy) for strategy in strategies):
                    try:
                        sentiment_source = await self._load_sentiment_source(inputs)
                    except (ValueError, OSError, psycopg.Error):
                        return await self._queue.fail_owned_job(
                            job.id,
                            worker_id=worker_id,
                            reason="sentiment_input_unavailable",
                        )
                compute_started = loop.time()
                evaluation = loop.run_in_executor(
                    self._backtest_executor,
                    _evaluate_candidate,
                    history,
                    strategies,
                    cast(float, inputs["initial_equity"]),
                    cast(float, inputs["fees_bps"]),
                    cast(float, inputs["slippage_bps"]),
                    str(inputs["timeframe"]),
                    sentiment_source,
                )
                if self._health is not None:
                    self._health.begin_compute()
                try:
                    simulation, metrics = await asyncio.shield(evaluation)
                finally:
                    if self._health is not None:
                        self._health.begin_database_phase()
        except TimeoutError:
            if not timeout.expired():
                raise
            try:
                return await self._stop_at_deadline(job, worker_id=worker_id, now=now)
            finally:
                if evaluation is not None:
                    if self._health is not None:
                        self._health.begin_compute()
                    try:
                        await asyncio.gather(evaluation, return_exceptions=True)
                    finally:
                        if self._health is not None:
                            self._health.begin_database_phase()
        except _CandidateEvaluationError as error:
            simulation = None
            metrics = None
            failure: str | None = str(error)
        else:
            failure = None

        if run["parallel_window"] is not None:
            completed_at = now or datetime.now(UTC)
            outcome: dict[str, object] = {"failure": failure}
            if simulation is not None and metrics is not None:
                outcome["metrics"] = asdict(metrics)
                outcome["trades"] = [
                    {
                        **asdict(trade),
                        "entry_time": trade.entry_time.isoformat(),
                        "exit_time": trade.exit_time.isoformat(),
                    }
                    for trade in simulation.trades
                ]
                if simulation.sentiment_inputs:
                    outcome["sentiment_inputs"] = [
                        item.to_dict() for item in simulation.sentiment_inputs
                    ]
            async with self._connection.transaction():
                if not await self._queue.stage_parallel_candidate(
                    job, worker_id=worker_id, outcome=outcome, now=completed_at
                ):
                    self._log_stale_compute(job, compute_started, loop.time())
                    return False
            async with self._connection.transaction():
                await self._accept_parallel(job.run_id, completed_at)
            return True

        async with self._connection.transaction():
            if not await self._queue.owns_lease(job.id, worker_id=worker_id, now=now):
                return False
            experiment_id: UUID | None = None
            if metrics is not None and simulation is not None:
                experiment_id = await self._persist_accepted_candidate(
                    job.run_id, job.candidate_index, members, run, simulation, metrics
                )
            completed = await self._queue.complete_candidate(
                job.id,
                worker_id=worker_id,
                score=metrics.total_return if metrics is not None else None,
                failure=failure,
                experiment_id=experiment_id,
                now=now,
            )
            if not completed:
                raise RuntimeError("candidate lease expired before result commit")
        if experiment_id is not None:
            logger.info(
                "candidate_experiment_completed",
                extra={
                    "job_id": str(job.id),
                    "experiment_id": str(experiment_id),
                    "worker_id": worker_id,
                    "job_class": job.job_class,
                    "run_id": str(job.run_id),
                },
            )
        return True

    @staticmethod
    def _log_stale_compute(job: Job, started: float | None, finished: float) -> None:
        if started is not None:
            logger.info(
                "parallel_candidate_stale_compute",
                extra={
                    "job_id": str(job.id),
                    "run_id": str(job.run_id),
                    "stale_compute_seconds": max(0.0, finished - started),
                },
            )

    async def _accept_parallel(self, run_id: UUID, now: datetime) -> None:
        cursor = await self._connection.execute(
            "SELECT id FROM search_runs WHERE id = %s FOR UPDATE", (run_id,)
        )
        if await cursor.fetchone() is None:
            return
        run = await self._queue.get_run(run_id)
        if run["state"] not in ("running", "pause_requested"):
            return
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
        index = cast(int, run["next_candidate_index"])
        failures = cast(int, run["failure_count"])
        duration = progress.limits.max_duration_seconds
        active_since = cast(datetime | None, run["active_since"])
        cutoff = cast(datetime | None, run["duration_cutoff_at"])
        if cutoff is None and duration is not None and active_since is not None:
            cutoff = active_since + timedelta(
                seconds=max(0.0, duration - cast(float, run["active_seconds"]))
            )
        while True:
            cursor = await self._connection.execute(
                """
                SELECT id, payload, outcome, evaluated_at FROM jobs
                WHERE run_id = %s AND job_class = 'candidate_evaluation'
                  AND candidate_index = %s AND state = 'succeeded' AND outcome IS NOT NULL
                FOR UPDATE
                """,
                (run_id, index),
            )
            row = await cursor.fetchone()
            if row is None:
                break
            job_id, payload, outcome, evaluated_at = row
            if cutoff is not None and evaluated_at > cutoff:
                break
            metric_data = outcome.get("metrics")
            experiment_id: UUID | None = None
            score: float | None = None
            if metric_data is not None:
                metrics = Metrics(**metric_data)
                score = metrics.total_return
                trades = tuple(
                    Trade(
                        side=trade["side"],
                        entry_time=_datetime(trade["entry_time"]),
                        entry_price=trade["entry_price"],
                        exit_time=_datetime(trade["exit_time"]),
                        exit_price=trade["exit_price"],
                        quantity=trade["quantity"],
                        pnl=trade["pnl"],
                        fees=trade["fees"],
                        exit_reason=trade["exit_reason"],
                    )
                    for trade in outcome["trades"]
                )
                inputs = cast(dict[str, object], run["inputs"])
                recorded_inputs = outcome.get("sentiment_inputs", [])
                if not isinstance(recorded_inputs, list):
                    raise ValueError("staged sentiment inputs must be a list")
                sentiment_inputs = tuple(
                    SentimentInput.from_dict(cast(Mapping[str, object], item))
                    for item in recorded_inputs
                )
                experiment_id = await self._persist_accepted_candidate(
                    run_id,
                    index,
                    payload["members"],
                    run,
                    Simulation(
                        trades,
                        (),
                        cast(float, inputs["initial_equity"]),
                        sentiment_inputs,
                    ),
                    metrics,
                )
            await self._connection.execute(
                """
                UPDATE jobs SET payload = (payload::jsonb || %s::jsonb)::json WHERE id = %s
                """,
                (
                    psycopg.types.json.Json(
                        {
                            "outcome": {
                                "score": score,
                                "failure": outcome.get("failure"),
                                "experiment_id": str(experiment_id) if experiment_id else None,
                            }
                        }
                    ),
                    job_id,
                ),
            )
            if outcome.get("failure") is not None:
                failures += 1
            index += 1
            reason = progress.observe(score, elapsed_seconds=_elapsed_seconds(run, evaluated_at))
            if reason is not None:
                break
        reason = progress.stop_reason
        if reason is None and cutoff is not None and now >= cutoff:
            reason = "max_duration"
        if reason is not None:
            await self._connection.execute(
                """
                UPDATE search_runs SET state = 'completed', stop_reason = %s,
                    stop_before_index = %s, duration_cutoff_at = %s,
                    completed_at = %s, active_since = NULL
                WHERE id = %s
                """,
                (reason, index, cutoff if reason == "max_duration" else None, now, run_id),
            )
            await self._connection.execute(
                """
                UPDATE jobs SET state = 'discarded', lock_owner = NULL,
                    lease_expires_at = NULL, completed_at = %s
                WHERE run_id = %s AND job_class = 'candidate_evaluation'
                  AND candidate_index >= %s AND state IN ('queued', 'running', 'succeeded')
                """,
                (now, run_id, index),
            )
            await self._connection.execute(
                """
                UPDATE jobs SET state = 'succeeded', completed_at = %s
                WHERE run_id = %s AND job_class = 'search_step' AND state = 'queued'
                """,
                (now, run_id),
            )
        await self._connection.execute(
            """
            UPDATE search_runs SET tested = %s, best_score = %s,
                no_improvement = %s, failure_count = %s, next_candidate_index = %s,
                current_candidate_index = CASE WHEN state = 'running' THEN %s ELSE NULL END
            WHERE id = %s
            """,
            (
                progress.tested,
                progress.best,
                progress.no_improvement,
                failures,
                index,
                index,
                run_id,
            ),
        )
        if run["state"] == "pause_requested" and reason is None:
            await self._queue._acknowledge_pause_if_idle(run_id, now)
        if run["state"] == "running" and reason is None:
            await self._queue._enqueue_step_if_absent(run_id, now)

    async def _persist_accepted_candidate(
        self,
        run_id: UUID,
        candidate_index: int,
        members: list[dict[str, object]],
        run: dict[str, object],
        simulation: Simulation,
        metrics: Metrics,
    ) -> UUID:
        inputs = cast(dict[str, object], run["inputs"])
        owner_id = cast(str, run["owner_id"])
        candidate_id = uuid5(NAMESPACE_URL, f"csl-search:{run_id}:{candidate_index}")
        parameters = {"children": members, "policy": "majority"}
        await StrategyDefinitionRepository(self._connection, owner_id=owner_id).add(
            StrategyDefinition(
                candidate_id,
                1,
                "composite",
                f"search-{run_id}-{candidate_index}",
                "search",
                parameters,
                {"type": "object"},
            )
        )
        algorithm_id, algorithm_version, cursor_format, is_versioned = _resolve_run_source_identity(
            inputs
        )
        provenance: dict[str, object] | None = None
        if is_versioned:
            provenance = {
                "children": members,
                "dataset_start": _datetime(inputs["start"]).astimezone(UTC).isoformat(),
                "dataset_end": _datetime(inputs["end"]).astimezone(UTC).isoformat(),
                "dataset_hash": str(inputs["dataset_hash"]),
                "combination_policy": "majority",
                "algorithm_id": algorithm_id,
                "algorithm_version": algorithm_version,
                "seed": cast(int, run["seed"]),
                "cursor_format": cursor_format or "index:v1",
                "candidate_index": candidate_index,
                "initial_equity": cast(float, inputs["initial_equity"]),
                "fees_bps": cast(float, inputs["fees_bps"]),
                "slippage_bps": cast(float, inputs["slippage_bps"]),
                "engine_version": ENGINE_VERSION,
                "source_digest": self._code_revision,
            }
        if simulation.sentiment_inputs:
            sentiment_config = inputs.get("sentiment")
            if not isinstance(sentiment_config, Mapping):
                raise ValueError("sentiment provenance config is missing")
            if provenance is None:
                provenance = {}
            provenance["sentiment"] = build_sentiment_provenance(
                sentiment_config, simulation.sentiment_inputs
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
            engine_version=ENGINE_VERSION,
            code_revision=self._code_revision,
            provenance=provenance,
        )
        experiment_id = await ExperimentRepository(self._connection).add(
            experiment_input, simulation, metrics, owner_id=owner_id
        )
        await ResultEventRepository(self._connection).commit(
            run_id,
            candidate_index,
            experiment_id,
            (
                experiment_input.symbol,
                experiment_input.timeframe,
                experiment_input.dataset_start,
                experiment_input.dataset_end,
            ),
        )
        await LeaderboardRepository(self._connection).refresh_context(
            experiment_input.symbol,
            experiment_input.timeframe,
            experiment_input.dataset_start,
            experiment_input.dataset_end,
            owner_id=owner_id,
        )
        return experiment_id

    async def _stop_at_deadline(self, job: Job, *, worker_id: str, now: datetime | None) -> bool:
        completed_at = now or datetime.now(UTC)
        async with self._connection.transaction():
            cursor = await self._connection.execute(
                """
                SELECT parallel_window, active_since, active_seconds, limits,
                       next_candidate_index, state
                FROM search_runs WHERE id = %s FOR UPDATE
                """,
                (job.run_id,),
            )
            run = await cursor.fetchone()
            if run is None or run[5] not in ("running", "pause_requested"):
                return False
            if run[0] is not None:
                if not await self._queue.owns_lease(job.id, worker_id=worker_id, now=completed_at):
                    return False
                duration = cast(float, run[3]["max_duration_seconds"])
                active_since = cast(datetime, run[1])
                cutoff = active_since + timedelta(seconds=max(0.0, duration - run[2]))
                await self._accept_parallel(job.run_id, cutoff)
                latest = await self._queue.get_run(job.run_id)
                if latest["state"] == "completed":
                    return True
                boundary = cast(int, latest["next_candidate_index"])
                await self._connection.execute(
                    """
                    UPDATE search_runs SET state = 'completed', stop_reason = 'max_duration',
                        duration_cutoff_at = %s, stop_before_index = %s,
                        completed_at = %s, active_since = NULL, current_candidate_index = NULL
                    WHERE id = %s
                    """,
                    (cutoff, boundary, completed_at, job.run_id),
                )
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'discarded', lock_owner = NULL,
                        lease_expires_at = NULL, completed_at = %s
                    WHERE run_id = %s AND job_class = 'candidate_evaluation'
                      AND candidate_index >= %s AND state IN ('queued', 'running', 'succeeded')
                    """,
                    (completed_at, job.run_id, boundary),
                )
                await self._connection.execute(
                    """
                    UPDATE jobs SET state = 'succeeded', lock_owner = NULL,
                        lease_expires_at = NULL, completed_at = %s
                    WHERE run_id = %s AND job_class = 'search_step'
                      AND state IN ('queued', 'running')
                    """,
                    (completed_at, job.run_id),
                )
                return True
            if not await self._queue.acknowledge(job.id, worker_id=worker_id, now=completed_at):
                return False
            await self._connection.execute(
                """
                UPDATE search_runs SET state = 'completed', stop_reason = 'max_duration',
                    completed_at = %s, current_candidate_index = NULL, active_since = NULL
                WHERE id = %s
                """,
                (completed_at, job.run_id),
            )
            return True

    async def _load_history(self, inputs: dict[str, object]) -> list[Candle]:
        def load() -> list[Candle]:
            with psycopg.connect(database_url(), connect_timeout=2) as connection:
                try:
                    return CandleRepository(connection).history(
                        str(inputs["symbol"]),
                        str(inputs["timeframe"]),
                        _datetime(inputs["start"]),
                        _datetime(inputs["end"]),
                    )
                except ValueError:
                    return []

        return await run_in_threadpool(load)

    async def _load_sentiment_source(self, inputs: dict[str, object]) -> AsOfSentimentSource:
        config = inputs.get("sentiment")
        if not isinstance(config, Mapping):
            raise ValueError("sentiment config is missing")
        window_seconds = config.get("window_seconds")
        model_version = config.get("model_version")
        score_mapping_version = config.get("score_mapping_version")
        if type(window_seconds) is not int or window_seconds < 1:
            raise ValueError("sentiment window_seconds must be a positive integer")
        if not isinstance(model_version, str) or not model_version:
            raise ValueError("sentiment model_version is required")
        if not isinstance(score_mapping_version, str) or not score_mapping_version:
            raise ValueError("sentiment score_mapping_version is required")
        async with self._connection.transaction():
            records = await SentimentRepository(self._connection).list_sentiment_records(
                coin=str(inputs["symbol"]),
                start=_datetime(inputs["start"]),
                end=_datetime(inputs["end"]),
                window_seconds=window_seconds,
                model_version=model_version,
                score_mapping_version=score_mapping_version,
            )
        return AsOfSentimentSource(
            records=tuple(records),
            coin=str(inputs["symbol"]),
            window_seconds=window_seconds,
            model_version=model_version,
            score_mapping_version=score_mapping_version,
        )


def _elapsed_seconds(run: dict[str, object], now: datetime) -> float:
    active_since = cast(datetime | None, run["active_since"])
    active = max(0.0, (now - active_since).total_seconds()) if active_since is not None else 0.0
    return cast(float, run["active_seconds"]) + active


def _datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    raise ValueError("search date input must be a datetime")


class _CandidateEvaluationError(ValueError):
    pass


def _evaluate_candidate(
    history: list[Candle],
    strategies: tuple[Strategy, ...],
    initial_equity: float,
    fees_bps: float,
    slippage_bps: float,
    timeframe: str,
    sentiment_source: AsOfSentimentSource | None = None,
) -> tuple[Simulation, Metrics]:
    try:
        simulation = simulate(
            history,
            CompositeStrategy(strategies, MajorityPolicy()),
            initial_equity=initial_equity,
            fees_bps=fees_bps,
            slippage_bps=slippage_bps,
            sentiment_source=sentiment_source.resolve if sentiment_source is not None else None,
        )
        metrics = evaluate(simulation, timeframe=timeframe)
        if any(value is not None and not isfinite(value) for value in asdict(metrics).values()):
            raise ValueError("candidate metrics must be finite")
        return simulation, metrics
    except MemoryError:
        raise
    except Exception as error:
        raise _CandidateEvaluationError(f"{type(error).__name__}: {error}") from error
