from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from psycopg import AsyncConnection

from lab.api import app
from lab.backtest.engine import Simulation
from lab.backtest.evaluation import Metrics
from lab.backtest.experiments import ExperimentInput, ExperimentRepository
from lab.leaderboard.persistence import LeaderboardRepository
from lab.leaderboard.ranking import LeaderboardScore
from lab.leaderboard.shadow import ShadowProjector, ShadowReader
from lab.search.queue import PostgresJobQueue
from lab.search.result_events import advance_context
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository

pytestmark = pytest.mark.no_auto_auth


@pytest.fixture(autouse=True)
def legacy_demo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.setattr(app.state, "trusted_demo_launcher", True, raising=False)


async def seed_context(*, refresh: bool = True) -> tuple[datetime, datetime, UUID, UUID]:
    minute_offset = uuid4().int % (365 * 24 * 60)
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(minutes=minute_offset)
    end = start + timedelta(days=1)
    strategy_id = uuid4()
    registry = create_default_registry()
    simulation = Simulation((), (1000.0, 1000.0), 1000.0)
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        "hash-1",
        strategy_id,
        1,
        {"period": 2},
        1000,
        0,
        0,
        1,
        "1",
        "revision",
    )
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection).add(
            StrategyDefinition(
                strategy_id,
                1,
                "rsi",
                f"Leaderboard {uuid4()}",
                "momentum",
                {"period": 2},
                registry.parameter_schema("rsi"),
            )
        )
        experiments = ExperimentRepository(connection)
        baseline = Metrics(0.1, 10, 0.8, 0.1, 3, 2.0, 1.0)
        better = Metrics(0.2, 20, 0.6, 0.05, 4, 3.0, 1.2)
        null = Metrics(0.0, 0, 0, 0, 0, None, None)
        first = await experiments.add(inputs, simulation, baseline)
        second = await experiments.add(inputs, simulation, better)
        await experiments.add(inputs, simulation, null)
        await connection.execute(
            """
            INSERT INTO experiments (
                id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                strategy_definition_id, strategy_version, combination, fees_bps,
                slippage_bps, seed, engine_version, code_revision, status, metrics, completed_at
            )
            SELECT %s, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                   strategy_definition_id, strategy_version, combination, fees_bps,
                   slippage_bps, seed, engine_version, code_revision, 'failed', metrics,
                   completed_at
            FROM experiments WHERE id = %s
            """,
            (uuid4(), first),
        )
        if refresh:
            await LeaderboardRepository(connection).refresh_context("BTCUSDT", "1m", start, end)
    return start, end, first, second


@pytest.mark.asyncio
async def test_shadow_rebuild_matches_visible_ranks_without_changing_visible_writer() -> None:
    start, end, first, second = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for _ in range(3):
            await advance_context(conn, context)
        visible = await LeaderboardRepository(conn).entries(*context)
        before = await conn.execute(
            "SELECT projected_revision FROM context_revisions "
            "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
            context,
        )
        assert (await before.fetchone())[0] == 0
        projector = ShadowProjector(conn)
        for _ in range(30):
            assert await projector.project_once()
            projected = await conn.execute(
                "SELECT projected_revision FROM context_revisions "
                "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
                context,
            )
            if (await projected.fetchone())[0] == 3:
                break
        else:
            pytest.fail("shadow projector did not reach this context")
        shadow = await conn.execute(
            """
            SELECT experiment_id, rank, score FROM shadow_leaderboard_entries
            WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
            ORDER BY rank
            """,
            context,
        )
        rows = await shadow.fetchall()
        assert [row[0] for row in rows] == [second, first]
        assert [(row[0], row[2]) for row in rows] == [
            (entry.experiment_id, pytest.approx(entry.score)) for entry in visible
        ]
        assert [row[1] for row in rows] == [1, 2]
        visible_after = await LeaderboardRepository(conn).entries(*context)
        assert [entry.experiment_id for entry in visible_after] == [second, first]


@pytest.mark.asyncio
async def test_oversized_context_reports_error_without_starving_other_contexts() -> None:
    start, end, first, _ = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    other_start, other_end, _, _ = await seed_context()
    other = ("BTCUSDT", "1m", other_start, other_end)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await advance_context(conn, context)
        await advance_context(conn, other)
        await conn.execute(
            """
            INSERT INTO experiments (
                id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                strategy_definition_id, strategy_version, combination, fees_bps,
                slippage_bps, seed, engine_version, code_revision, status, metrics, completed_at
            )
            SELECT gen_random_uuid(), symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                   strategy_definition_id, strategy_version, combination, fees_bps,
                   slippage_bps, seed, engine_version, code_revision, status, metrics, completed_at
            FROM experiments CROSS JOIN generate_series(1, 998) WHERE id = %s
            """,
            (first,),
        )
        projector = ShadowProjector(conn)
        for _ in range(35):
            assert await projector.project_once()
            progress = await conn.execute(
                "SELECT projected_revision FROM context_revisions "
                "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
                other,
            )
            other_revision = (await progress.fetchone())[0]
            oversized = await conn.execute(
                """
                SELECT projected_revision, projection_error FROM context_revisions
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                """,
                context,
            )
            oversized_state = await oversized.fetchone()
            if other_revision == 1 and oversized_state == (0, "context_trial_limit_exceeded"):
                break
        else:
            pytest.fail("oversized context starved another context")
        assert oversized_state == (0, "context_trial_limit_exceeded")
        healthy = await conn.execute(
            """
            SELECT projected_revision, projection_error FROM context_revisions
            WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
            """,
            other,
        )
        assert await healthy.fetchone() == (1, None)
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        reported = await client.get(
            "/api/leaderboard/shadow",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
    assert reported.status_code == 200
    assert reported.json()["stale"] is True
    assert reported.json()["error"] == "context_trial_limit_exceeded"


@pytest.mark.asyncio
async def test_unknown_event_version_preserves_visible_rows_until_rebuild() -> None:
    start, end, first, second = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    event_id = uuid4()
    run_id = uuid4()
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await PostgresJobQueue(conn).create_run(
            run_id=run_id, seed=17, inputs={}, limits={"max_candidates": 1}
        )
        await advance_context(conn, context)
        await conn.execute(
            """
            INSERT INTO result_outbox (
                event_id, event_type, schema_version, run_id, candidate_index,
                experiment_id, symbol, timeframe, dataset_start, dataset_end,
                source_revision, occurred_at
            ) VALUES (%s, 'ResultCommitted', 99, %s, 0, %s, %s, %s, %s, %s, 1, now())
            """,
            (event_id, run_id, first, *context),
        )
        projector = ShadowProjector(conn)
        for _ in range(30):
            assert await projector.project_once()
            state = await conn.execute(
                """
                SELECT projected_revision, projection_error FROM context_revisions
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                """,
                context,
            )
            if (await state.fetchone())[1] == "unsupported_result_event":
                break
        else:
            pytest.fail("unknown event version was not reported")
        visible = await LeaderboardRepository(conn).entries(*context)
        assert [item.experiment_id for item in visible] == [second, first]
        async with await AsyncConnection.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
            await admin.execute(
                "UPDATE result_outbox SET schema_version = 1 WHERE event_id = %s", (event_id,)
            )
        await conn.execute(
            """
            UPDATE context_revisions SET last_attempt_at = now() - interval '6 seconds'
            WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
            """,
            context,
        )
        for _ in range(35):
            assert await ShadowProjector(conn).project_once()
            recovered = await conn.execute(
                """
                SELECT projected_revision, projection_error FROM context_revisions
                WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
                """,
                context,
            )
            if await recovered.fetchone() == (1, None):
                break
        else:
            pytest.fail("corrected event was not rebuilt")


@pytest.mark.asyncio
async def test_historical_context_rebuild_uses_backfill_revision_without_fabricating_events() -> (
    None
):
    start, end, first, second = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await conn.execute(
            """
            INSERT INTO context_revisions (
                symbol, timeframe, dataset_start, dataset_end, source_revision, historical_count
            ) VALUES (%s, %s, %s, %s, 3, 3)
            """,
            context,
        )
        for _ in range(35):
            assert await ShadowProjector(conn).project_once()
            progress = await conn.execute(
                "SELECT projected_revision FROM context_revisions "
                "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
                context,
            )
            if (await progress.fetchone())[0] == 3:
                break
        else:
            pytest.fail("historical context was not projected")
        rows = await conn.execute(
            "SELECT experiment_id FROM shadow_leaderboard_entries "
            "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s "
            "ORDER BY rank",
            context,
        )
        assert [row[0] for row in await rows.fetchall()] == [second, first]
        pointers = await conn.execute(
            "SELECT count(*) FROM result_outbox "
            "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
            context,
        )
        assert (await pointers.fetchone())[0] == 0


@pytest.mark.asyncio
async def test_shadow_accepts_exactly_one_thousand_trials_in_one_context() -> None:
    start, end, _, second = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await conn.execute(
            """
            INSERT INTO experiments (
                id, symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                strategy_definition_id, strategy_version, combination, fees_bps,
                slippage_bps, seed, engine_version, code_revision, status, metrics, completed_at
            )
            SELECT gen_random_uuid(), symbol, timeframe, dataset_start, dataset_end, dataset_hash,
                   strategy_definition_id, strategy_version, combination, fees_bps,
                   slippage_bps, seed, engine_version, code_revision, status, metrics, completed_at
            FROM experiments CROSS JOIN generate_series(1, 997) WHERE id = %s
            """,
            (second,),
        )
        await advance_context(conn, context)
        for _ in range(40):
            assert await ShadowProjector(conn).project_once()
            progress = await conn.execute(
                "SELECT projected_revision, projection_error FROM context_revisions "
                "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
                context,
            )
            if (await progress.fetchone()) == (1, None):
                break
        else:
            pytest.fail("one-thousand-trial context was not projected")
        ranks = await conn.execute(
            "SELECT count(*), max(rank) FROM shadow_leaderboard_entries "
            "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
            context,
        )
        assert await ranks.fetchone() == (999, 999)


@pytest.mark.asyncio
async def test_shadow_uses_visible_tie_breaks_and_excludes_null_metrics() -> None:
    start, end, first, second = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        inputs, metrics, _ = await ExperimentRepository(conn).get(second)
        tied = await ExperimentRepository(conn).add(
            inputs, Simulation((), (1000.0, 1000.0), 1000.0), metrics
        )
        await LeaderboardRepository(conn).refresh_context(*context)
        await advance_context(conn, context)
        for _ in range(45):
            assert await ShadowProjector(conn).project_once()
            state = await conn.execute(
                "SELECT projected_revision FROM context_revisions "
                "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
                context,
            )
            if (await state.fetchone())[0] == 1:
                break
        else:
            pytest.fail("tie context not projected")
        shadow = await conn.execute(
            "SELECT experiment_id FROM shadow_leaderboard_entries "
            "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s "
            "ORDER BY rank",
            context,
        )
        ids = [row[0] for row in await shadow.fetchall()]
        visible = await LeaderboardRepository(conn).entries(*context)
        assert ids == [second, tied, first]
        assert ids == [entry.experiment_id for entry in visible]


@pytest.mark.asyncio
async def test_staged_api_reports_lag_and_rebuild_without_cutting_over_visible_rank() -> None:
    start, end, first, second = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    params = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": start.isoformat(),
        "end": end.isoformat(),
    }
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await advance_context(conn, context)
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        stale = await client.get("/api/leaderboard/shadow", params=params)
        legacy = await client.get("/api/leaderboard", params=params)
    assert stale.status_code == 200
    assert stale.json()["source_revision"] == 1
    assert stale.json()["projected_revision"] == 0
    assert stale.json()["stale"] is True
    assert stale.json()["rows"] == []
    assert [row["experiment_id"] for row in legacy.json()] == [str(second), str(first)]
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for _ in range(50):
            assert await ShadowProjector(conn).project_once()
            progress = await conn.execute(
                "SELECT projected_revision FROM context_revisions "
                "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
                context,
            )
            if (await progress.fetchone())[0] == 1:
                break
        else:
            pytest.fail("staged API context not projected")
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        caught_up = await client.get("/api/leaderboard/shadow", params=params)
        readable = await client.get(f"/api/experiments/{first}")
    assert caught_up.status_code == 200
    assert caught_up.json()["stale"] is False
    assert caught_up.json()["projected_revision"] == 1
    assert [row["experiment_id"] for row in caught_up.json()["rows"]] == [
        str(second),
        str(first),
    ]
    assert caught_up.json()["comparison"]["matches_visible"] is True
    assert readable.status_code == 200
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        inputs, _, _ = await ExperimentRepository(conn).get(first)
        async with conn.transaction():
            new_experiment = await ExperimentRepository(conn).add(
                inputs,
                Simulation((), (1000.0, 1000.0), 1000.0),
                Metrics(0.3, 30, 0.8, 0.05, 5, 4.0, 2.0),
            )
            await advance_context(conn, context)
            await LeaderboardRepository(conn).refresh_context(*context)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        lagged = await client.get("/api/leaderboard/shadow", params=params)
        still_visible = await client.get("/api/leaderboard", params=params)
        persisted = await client.get(f"/api/experiments/{new_experiment}")
    assert lagged.json()["source_revision"] == 2
    assert lagged.json()["projected_revision"] == 1
    assert lagged.json()["stale"] is True
    assert lagged.json()["comparison"]["matches_visible"] is None
    assert persisted.status_code == 200
    assert str(new_experiment) in [row["experiment_id"] for row in still_visible.json()]


@pytest.mark.asyncio
async def test_shadow_projector_process_restarts_and_catches_up_from_postgres() -> None:
    start, end, _, _ = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await advance_context(conn, context)

    async def run_until(revision: int) -> None:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "lab.leaderboard.shadow_worker",
            env={
                **os.environ,
                "DATABASE_URL": os.environ.get(
                    "PROJECTOR_DATABASE_URL", os.environ["DATABASE_URL"]
                ),
                "LAB_WORKLOAD_ROLE": "projector",
            },
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            async with asyncio.timeout(35):
                while True:
                    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as reader:
                        state = await reader.execute(
                            """
                            SELECT projected_revision FROM context_revisions
                            WHERE symbol = %s AND timeframe = %s
                              AND dataset_start = %s AND dataset_end = %s
                            """,
                            context,
                        )
                        if (await state.fetchone())[0] == revision:
                            break
                    if process.returncode is not None:
                        raise AssertionError("shadow projector exited before catching up")
                    await asyncio.sleep(0.05)
        finally:
            if process.returncode is None:
                process.terminate()
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=5)
            assert process.returncode == 0, stderr.decode(errors="replace")

    await run_until(1)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await advance_context(conn, context)
    await run_until(2)


@pytest.mark.asyncio
async def test_staged_comparison_reads_one_snapshot_during_a_concurrent_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start, end, first, _ = await seed_context()
    context = ("BTCUSDT", "1m", start, end)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        await advance_context(conn, context)
        for _ in range(100):
            assert await ShadowProjector(conn).project_once()
            state = await conn.execute(
                "SELECT projected_revision FROM context_revisions "
                "WHERE symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s",
                context,
            )
            if (await state.fetchone())[0] == 1:
                break
        else:
            pytest.fail("snapshot context was not projected")
    original_status = ShadowReader.status

    async def commit_between_reads(
        reader: ShadowReader,
        requested: tuple[str, str, datetime, datetime],
        *,
        owner_id: str = "legacy:quarantine",
    ) -> tuple[int, int, str | None, list[tuple[UUID, int, float, datetime]]]:
        result = await original_status(reader, requested, owner_id=owner_id)
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as writer:
            inputs, _, _ = await ExperimentRepository(writer).get(first)
            async with writer.transaction():
                await ExperimentRepository(writer).add(
                    inputs,
                    Simulation((), (1000.0, 1000.0), 1000.0),
                    Metrics(0.5, 50, 0.9, 0.01, 4, 4.0, 2.0),
                )
                await advance_context(writer, context)
                await LeaderboardRepository(writer).refresh_context(*context)
        return result

    monkeypatch.setattr(ShadowReader, "status", commit_between_reads)
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        response = await client.get(
            "/api/leaderboard/shadow",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
    assert response.status_code == 200
    assert (response.json()["source_revision"], response.json()["projected_revision"]) == (1, 1)
    assert response.json()["comparison"]["matches_visible"] is True


@pytest.mark.asyncio
async def test_leaderboard_materializes_context_ranks_and_recomputes_score() -> None:
    start, end, first, second = await seed_context()
    new_formula = LeaderboardScore(return_weight=0, win_weight=1, risk_weight=0)
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        repository = LeaderboardRepository(connection)
        entries = await repository.entries("BTCUSDT", "1m", start, end)
        assert [entry.experiment_id for entry in entries] == [second, first]
        other = await repository.entries("ETHUSDT", "1m", start, end)
        assert other == []
        changed = await repository.entries(
            "BTCUSDT",
            "1m",
            start,
            end,
            formula=new_formula,
        )
        assert changed[0].experiment_id == first
        assert changed[0].score == pytest.approx(80)
        await repository.refresh_context(
            "BTCUSDT",
            "1m",
            start,
            end,
            formula=new_formula,
        )
        stored = await connection.execute(
            "SELECT score FROM leaderboard_entries WHERE experiment_id = %s", (first,)
        )
        assert (await stored.fetchone())[0] == pytest.approx(80)

    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        response = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
    assert response.status_code == 200
    assert [row["experiment_id"] for row in response.json()] == [str(first), str(second)]
    assert [row["score"] for row in response.json()] == pytest.approx([80, 60])

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        experiments = ExperimentRepository(connection)
        inputs, _, _ = await experiments.get(first)
        golden = Metrics(0.2, 20, 0.6, 0.1, 3, 2, 1)
        golden_id = await experiments.add(
            inputs,
            Simulation((), (1000.0, 1000.0), 1000.0),
            golden,
        )
        repository = LeaderboardRepository(connection)
        await repository.refresh_context("BTCUSDT", "1m", start, end)

        stored_input, stored_metrics, stored_trades = await experiments.get(golden_id)
        stored_score = await connection.execute(
            "SELECT score FROM leaderboard_entries WHERE experiment_id = %s", (golden_id,)
        )
        stored_score_row = await stored_score.fetchone()
        entries = await repository.entries("BTCUSDT", "1m", start, end)

    assert stored_input == inputs
    assert stored_metrics == golden
    assert stored_trades == ()
    assert stored_score_row is not None
    assert stored_score_row[0] == pytest.approx(66)
    assert [entry.experiment_id for entry in entries] == [second, first, golden_id]


@pytest.mark.asyncio
async def test_concurrent_refreshes_publish_one_ranking_for_a_new_context() -> None:
    start, end, first, second = await seed_context(refresh=False)
    context = ("BTCUSDT", "1m", start, end)
    database_url = os.environ["DATABASE_URL"]
    async with (
        await AsyncConnection.connect(database_url) as writer,
        await AsyncConnection.connect(database_url) as concurrent_writer,
    ):
        repository = LeaderboardRepository(writer)
        async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
            async with writer.transaction():
                await repository.refresh_context(*context)
                tasks.create_task(
                    LeaderboardRepository(concurrent_writer).refresh_context(*context)
                )
                while True:
                    blockers = await writer.execute(
                        "SELECT pg_blocking_pids(%s)", (concurrent_writer.info.backend_pid,)
                    )
                    if writer.info.backend_pid in (await blockers.fetchone())[0]:
                        break
        assert [row.experiment_id for row in await repository.entries(*context)] == [second, first]


@pytest.mark.asyncio
async def test_leaderboard_api_sorts_and_returns_traceability() -> None:
    start, end, _, _ = await seed_context()
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        response = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "sort_by": "total_return",
                "limit": 1,
            },
        )
        invalid = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "XRPUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
    assert response.status_code == 200
    assert len(response.json()) == 1
    row = response.json()[0]
    assert {
        "experiment_id",
        "strategy_definition_id",
        "strategy_version",
        "parameters",
        "dataset_hash",
        "score",
        "metrics",
    } <= row.keys()
    assert invalid.status_code == 400


@pytest.mark.asyncio
async def test_leaderboard_api_default_top_k_drawdown_sort_and_null_exclusion() -> None:
    minute_offset = uuid4().int % (365 * 24 * 60)
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(minutes=minute_offset)
    end = start + timedelta(days=2)
    strategy_id = uuid4()
    registry = create_default_registry()
    simulation = Simulation((), (1000.0, 1000.0), 1000.0)
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        "hash-top-k",
        strategy_id,
        1,
        {"period": 2},
        1000,
        0,
        0,
        1,
        "1",
        "revision",
    )
    expected_ranked: list[UUID] = []
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection).add(
            StrategyDefinition(
                strategy_id,
                1,
                "rsi",
                f"TopK {uuid4()}",
                "momentum",
                {"period": 2},
                registry.parameter_schema("rsi"),
            )
        )
        experiments = ExperimentRepository(connection)
        for index in range(12):
            metrics = Metrics(
                total_return=0.05 + index * 0.01,
                net_pnl=10.0 + index,
                win_rate=0.5,
                max_drawdown=0.30 - index * 0.02,
                trade_count=3,
                profit_factor=2.0,
                sharpe_ratio=1.0 + index * 0.1,
            )
            expected_ranked.append(await experiments.add(inputs, simulation, metrics))
        null_sharpe_id = await experiments.add(
            inputs, simulation, Metrics(0.9, 90, 0.9, 0.001, 5, 4.0, None)
        )
        zero_trade_id = await experiments.add(
            inputs, simulation, Metrics(0.0, 0.0, 0.0, 0.0, 0, None, None)
        )
        await LeaderboardRepository(connection).refresh_context("BTCUSDT", "1m", start, end)

    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        default_view = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
        drawdown_asc = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "sort_by": "max_drawdown",
                "limit": 20,
            },
        )
        drawdown_desc = await client.get(
            "/api/leaderboard",
            params={
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "sort_by": "max_drawdown",
                "descending": True,
                "limit": 20,
            },
        )
    assert default_view.status_code == 200
    default_rows = default_view.json()
    assert len(default_rows) == 10
    assert [UUID(row["experiment_id"]) for row in default_rows] == list(reversed(expected_ranked))[
        :10
    ]
    assert drawdown_asc.status_code == 200
    asc_ids = [UUID(row["experiment_id"]) for row in drawdown_asc.json()]
    assert asc_ids == list(reversed(expected_ranked))
    assert null_sharpe_id not in asc_ids
    assert zero_trade_id not in asc_ids
    assert drawdown_desc.status_code == 200
    desc_ids = [UUID(row["experiment_id"]) for row in drawdown_desc.json()]
    assert desc_ids == expected_ranked
    assert null_sharpe_id not in desc_ids
    assert zero_trade_id not in desc_ids


@pytest.mark.asyncio
async def test_committed_leaderboard_refresh_notifies_other_processes() -> None:
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as listener:
        await listener.execute("LISTEN leaderboard_updated")
        start, end, _, _ = await seed_context()
        async with asyncio.timeout(3):
            events = listener.notifies(stop_after=1)
            try:
                notification = await anext(events)
            finally:
                await events.aclose()
        assert json.loads(notification.payload) == {
            "owner_id": "legacy:quarantine",
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "start": start.isoformat(),
            "end": end.isoformat(),
        }


async def _seed_owner_experiments(
    connection: AsyncConnection,
    owner_id: str,
    start: datetime,
    end: datetime,
    metrics_list: list[Metrics],
) -> list[UUID]:
    strategy_id = uuid4()
    registry = create_default_registry()
    simulation = Simulation((), (1000.0, 1000.0), 1000.0)
    await StrategyDefinitionRepository(connection).add(
        StrategyDefinition(
            strategy_id,
            1,
            "rsi",
            f"Owner Leaderboard {uuid4()}",
            "momentum",
            {"period": 2},
            registry.parameter_schema("rsi"),
        ),
        owner_id=owner_id,
    )
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        "hash-1",
        strategy_id,
        1,
        {"period": 2},
        1000,
        0,
        0,
        1,
        "1",
        "revision",
    )
    repo = ExperimentRepository(connection)
    return [await repo.add(inputs, simulation, m, owner_id=owner_id) for m in metrics_list]


@pytest.mark.asyncio
async def test_two_owners_same_context_isolate_visible_and_shadow_ranks() -> None:
    minute_offset = uuid4().int % (365 * 24 * 60)
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(minutes=minute_offset)
    end = start + timedelta(days=1)
    context = ("BTCUSDT", "1m", start, end)
    alice = f"oidc:alice-{uuid4()}"
    bob = f"oidc:bob-{uuid4()}"

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        alice_ids = await _seed_owner_experiments(
            conn,
            alice,
            start,
            end,
            [
                Metrics(0.1, 10, 0.8, 0.1, 3, 2.0, 1.0),
                Metrics(0.2, 20, 0.6, 0.05, 4, 3.0, 1.2),
                Metrics(0.0, 0, 0.0, 0.0, 0, None, None),
            ],
        )
        bob_ids = await _seed_owner_experiments(
            conn,
            bob,
            start,
            end,
            [
                Metrics(0.5, 50, 0.9, 0.02, 6, 4.0, 2.0),
            ],
        )
        repo = LeaderboardRepository(conn)
        await repo.refresh_context(*context, owner_id=alice)
        await repo.refresh_context(*context, owner_id=bob)

        await advance_context(conn, context, owner_id=alice)
        await advance_context(conn, context, owner_id=alice)
        await advance_context(conn, context, owner_id=bob)

        projector = ShadowProjector(conn)
        for _ in range(30):
            if not await projector.project_once():
                break

        alice_visible = await repo.entries(*context, owner_id=alice, limit=10)
        bob_visible = await repo.entries(*context, owner_id=bob, limit=10)
        assert [e.experiment_id for e in alice_visible] == [alice_ids[1], alice_ids[0]]
        assert [e.experiment_id for e in bob_visible] == [bob_ids[0]]

        alice_src, alice_proj, alice_err, alice_shadow = await ShadowReader(conn).status(
            context, owner_id=alice
        )
        bob_src, bob_proj, bob_err, bob_shadow = await ShadowReader(conn).status(
            context, owner_id=bob
        )
        assert (alice_src, alice_proj, alice_err) == (2, 2, None)
        assert (bob_src, bob_proj, bob_err) == (1, 1, None)
        assert [r[0] for r in alice_shadow] == [alice_ids[1], alice_ids[0]]
        assert [r[0] for r in bob_shadow] == [bob_ids[0]]


@pytest.mark.asyncio
async def test_unknown_outbox_event_errors_only_owning_context_and_preserves_experiment() -> None:
    minute_offset = uuid4().int % (365 * 24 * 60)
    start = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(minutes=minute_offset)
    end = start + timedelta(days=1)
    context = ("BTCUSDT", "1m", start, end)
    alice = f"oidc:alice-{uuid4()}"
    bob = f"oidc:bob-{uuid4()}"

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        alice_ids = await _seed_owner_experiments(
            conn, alice, start, end, [Metrics(0.1, 10, 0.8, 0.1, 3, 2.0, 1.0)]
        )
        bob_ids = await _seed_owner_experiments(
            conn, bob, start, end, [Metrics(0.2, 20, 0.9, 0.05, 4, 3.0, 1.5)]
        )
        run_id = uuid4()
        await conn.execute(
            "INSERT INTO search_runs (id, owner_id, state, seed, inputs, limits) "
            "VALUES (%s, %s, 'completed', 1, '{}', '{}')",
            (run_id, alice),
        )
        alice_rev = await advance_context(conn, context, owner_id=alice)
        await conn.execute(
            """
            INSERT INTO result_outbox (
                event_id, event_type, schema_version, run_id, candidate_index,
                experiment_id, symbol, timeframe, dataset_start, dataset_end,
                source_revision, occurred_at, owner_id
            ) VALUES (%s, 'UnknownEvent', 99, %s, 0, %s, %s, %s, %s, %s, %s, now(), %s)
            """,
            (uuid4(), run_id, alice_ids[0], *context, alice_rev, alice),
        )
        await advance_context(conn, context, owner_id=bob)

        projector = ShadowProjector(conn)
        for _ in range(30):
            if not await projector.project_once():
                break

        alice_src, alice_proj, alice_err, _ = await ShadowReader(conn).status(
            context, owner_id=alice
        )
        bob_src, bob_proj, bob_err, bob_shadow = await ShadowReader(conn).status(
            context, owner_id=bob
        )
        assert alice_src == 1
        assert alice_proj == 0
        assert alice_err == "unsupported_result_event"
        assert (bob_src, bob_proj, bob_err) == (1, 1, None)
        assert [r[0] for r in bob_shadow] == [bob_ids[0]]

        loaded = await ExperimentRepository(conn).get(alice_ids[0], owner_id=alice)
        assert loaded is not None


@pytest.mark.asyncio
async def test_ws_ticket_mint_consume_and_replay_rejection() -> None:
    from lab.platform.ws_tickets import consume_ticket, hash_ticket, mint_ticket

    owner = f"oidc:alice-{uuid4()}"
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        raw_ticket, _ = await mint_ticket(conn, owner, ttl_seconds=30)
        assert await consume_ticket(conn, raw_ticket) == owner
        assert await consume_ticket(conn, raw_ticket) is None

        expired_ticket, _ = await mint_ticket(conn, owner, ttl_seconds=30)
        await conn.execute(
            "UPDATE ws_tickets SET expires_at = now() - interval '1 second' WHERE ticket_hash = %s",
            (hash_ticket(expired_ticket),),
        )
        assert await consume_ticket(conn, expired_ticket) is None
