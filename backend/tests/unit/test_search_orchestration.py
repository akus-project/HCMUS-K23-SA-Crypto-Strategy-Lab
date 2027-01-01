from __future__ import annotations

import asyncio
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from lab.market import Candle
from lab.search.orchestration import _evaluate_candidate
from lab.strategy import create_default_registry


@pytest.mark.asyncio
async def test_candidate_evaluation_inputs_are_picklable_for_bounded_process_execution() -> None:
    registry = create_default_registry()
    strategies = (
        registry.create("moving_average", {"fast_window": 1, "slow_window": 2}),
        registry.create("rsi", {"period": 2}),
    )
    start = datetime(2026, 1, 1, tzinfo=UTC)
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
        for index, price in enumerate((100, 110, 120, 90, 80))
    ]
    loop = asyncio.get_running_loop()

    with ProcessPoolExecutor(max_workers=1) as executor:
        simulation, metrics = await loop.run_in_executor(
            executor,
            _evaluate_candidate,
            history,
            strategies,
            1000.0,
            0.0,
            0.0,
            "1m",
        )

    assert simulation.initial_equity == 1000
    assert metrics.trade_count >= 0


def test_two_algorithm_versions_producing_same_candidate_yield_identical_results() -> None:
    from uuid import uuid4

    from lab.search.registry import create_default_candidate_registry
    from lab.strategy import StrategyDefinition, StrategyDefinitionResolver

    registry = create_default_registry()
    defs = [
        StrategyDefinition(
            uuid4(),
            1,
            "moving_average",
            "MA",
            "trend",
            {"fast_window": 1, "slow_window": 2},
            registry.parameter_schema("moving_average"),
        ),
        StrategyDefinition(
            uuid4(),
            1,
            "rsi",
            "RSI",
            "momentum",
            {"period": 2, "oversold": 30.0, "overbought": 70.0},
            registry.parameter_schema("rsi"),
        ),
    ]
    candidate_registry = create_default_candidate_registry()
    lex_source = candidate_registry.resolve(
        "lexicographic_composite", "1", defs, registry, seed=42, cursor_format="index:v1"
    )
    rnd_source = candidate_registry.resolve(
        "random_composite", "1", defs, registry, seed=42, cursor_format="index:v1"
    )
    lex_cand = lex_source.at(0)
    rnd_cand = rnd_source.at(0)
    assert lex_cand is not None and rnd_cand is not None
    # With 2 single-version definitions, there is 1 composite candidate so both match at index 0.
    assert lex_cand == rnd_cand
    assert lex_source.at(1) is None

    start = datetime(2026, 1, 1, tzinfo=UTC)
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
        for index, price in enumerate((100, 110, 120, 90, 80))
    ]
    strats_a = tuple(registry.create(d.strategy_type, d.parameters) for d in defs)
    strats_b = tuple(registry.create(d.strategy_type, d.parameters) for d in defs)
    assert _evaluate_candidate(history, strats_a, 1000.0, 0.0, 0.0, "1m") == _evaluate_candidate(
        history, strats_b, 1000.0, 0.0, 0.0, "1m"
    )
    assert StrategyDefinitionResolver is not None


def test_candidate_registry_rejects_unknown_version_or_cursor_without_random_fallback() -> None:
    from uuid import uuid4

    from lab.search.registry import create_default_candidate_registry
    from lab.strategy import StrategyDefinition

    registry = create_default_registry()
    defs = [
        StrategyDefinition(
            uuid4(), 1, "moving_average", "MA", "trend", {"fast_window": 1, "slow_window": 2}, {}
        ),
        StrategyDefinition(uuid4(), 1, "rsi", "RSI", "momentum", {"period": 2}, {}),
    ]
    candidate_registry = create_default_candidate_registry()
    with pytest.raises(ValueError, match="incompatible candidate source"):
        candidate_registry.resolve("lexicographic_composite", "99", defs, registry, seed=1)
    with pytest.raises(ValueError, match="incompatible cursor format"):
        candidate_registry.resolve(
            "lexicographic_composite", "1", defs, registry, seed=1, cursor_format="index:v2"
        )


@pytest.mark.asyncio
async def test_orchestrator_rejects_incompatible_resume_without_writing_candidate() -> None:
    from uuid import uuid4

    from lab.search.orchestration import SearchOrchestrator
    from lab.search.queue import Job

    executed_sql: list[tuple[str, object]] = []
    run_id = uuid4()
    job_id = uuid4()

    class FakeCursor:
        def __init__(self, row: object) -> None:
            self._row = row

        async def fetchone(self) -> object:
            return self._row

    class FakeTransaction:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(self, *args: object) -> None:
            return None

    class FakeConnection:
        def transaction(self) -> FakeTransaction:
            return FakeTransaction()

        async def execute(self, sql: str, params: object = None) -> FakeCursor:
            executed_sql.append((sql, params))
            if "SELECT state FROM search_runs" in sql:
                return FakeCursor(("running",))
            return FakeCursor(None)

    conn = FakeConnection()
    orchestrator = SearchOrchestrator(conn, create_default_registry())  # type: ignore[arg-type]

    async def fake_owns_lease(*args: object, **kwargs: object) -> bool:
        return True

    async def fake_get_run(*args: object, **kwargs: object) -> dict[str, object]:
        return {
            "id": run_id,
            "state": "running",
            "seed": 7,
            "owner_id": "legacy:quarantine",
            "tested": 0,
            "best_score": None,
            "no_improvement": 0,
            "active_seconds": 0.0,
            "active_since": None,
            "next_candidate_index": 0,
            "limits": {"max_candidates": 5},
            "inputs": {
                "algorithm_id": "unknown_algo",
                "algorithm_version": "2",
                "cursor_format": "index:v1",
                "strategy_versions": [],
            },
        }

    enqueued: list[object] = []

    async def fake_enqueue(*args: object, **kwargs: object) -> None:
        enqueued.append(args)

    orchestrator._queue.owns_lease = fake_owns_lease  # type: ignore[method-assign]
    orchestrator._queue.get_run = fake_get_run  # type: ignore[method-assign]
    orchestrator._queue.enqueue = fake_enqueue  # type: ignore[method-assign]

    job = Job(
        id=job_id,
        run_id=run_id,
        job_class="search_step",
        candidate_index=None,
        payload={},
        state="running",
        attempts=1,
        run_after=datetime.now(UTC),
        lock_owner="worker-1",
        lease_expires_at=datetime.now(UTC) + timedelta(seconds=30),
        last_error=None,
        created_at=datetime.now(UTC),
        started_at=datetime.now(UTC),
        completed_at=None,
    )
    handled = await orchestrator.handle_step(job, worker_id="worker-1")
    assert handled is True
    assert enqueued == []
    assert any("incompatible_identity" in sql for sql, _ in executed_sql)
