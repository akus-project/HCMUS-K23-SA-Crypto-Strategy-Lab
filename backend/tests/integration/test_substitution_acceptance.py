"""Issue #64 substitution evidence using the registered #77 implementations."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from psycopg import AsyncConnection
from test_search_queue import definitions, search_inputs

from lab.backtest.engine import simulate
from lab.backtest.evaluation import evaluate
from lab.backtest.experiments import ExperimentRepository, dataset_hash
from lab.backtest.trace import trace_experiment
from lab.leaderboard.persistence import LeaderboardRepository
from lab.market import Candle
from lab.market.binance import BinanceMarketSource
from lab.market.persistence import CandleRepository
from lab.market.recorded import normalize_recorded_candles
from lab.search.queue import PostgresJobQueue
from lab.strategy import StrategyDefinition, create_default_registry, declared_indicators
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.resolution import StrategyDefinitionResolver


def macd_history() -> list[Candle]:
    # Prices and periods are the merged #77 prefix/composite fixture.
    start = datetime(2032, 1, 1, tzinfo=UTC)
    return [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=i),
            Decimal(price),
            Decimal(price + 1),
            Decimal(price - 1),
            Decimal(price),
            Decimal("10"),
            True,
        )
        for i, price in enumerate((10, 11, 12, 15, 19, 12, 10, 9))
    ]


@pytest.mark.asyncio
async def test_registered_macd_catalog_composite_evaluation_and_verified_trace(
    record_property,
) -> None:
    registry = create_default_registry()
    candles = macd_history()
    async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=15) as client:
        catalog = await client.get("/api/strategies")
        catalog.raise_for_status()
        macd_catalog = next(x for x in catalog.json()["strategies"] if x["id"] == "macd")
        assert set(macd_catalog["parameter_schema"]["properties"]) == {
            "fast_period",
            "slow_period",
            "signal_period",
        }
        children = []
        for kind, parameters in (
            ("macd", {"fast_period": 2, "slow_period": 3, "signal_period": 2}),
            ("moving_average", {"fast_window": 2, "slow_window": 3}),
        ):
            response = await client.post(
                "/api/strategy-definitions",
                json={
                    "strategy_type": kind,
                    "name": f"substitution {uuid4()}",
                    "parameters": parameters,
                },
            )
            assert response.status_code == 201, response.text
            value = response.json()
            children.append({"strategy_id": value["strategy_id"], "version": value["version"]})
        composite = StrategyDefinition(
            uuid4(),
            1,
            "composite",
            f"MACD composition {uuid4()}",
            "test",
            {"children": children, "policy": "majority"},
            {},
        )
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            for candle in candles:
                CandleRepository(connection).upsert(candle)
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            cursor = await connection.execute(
                "SELECT owner_id FROM strategy_definitions WHERE strategy_id = %s AND version = %s",
                (UUID(children[0]["strategy_id"]), children[0]["version"]),
            )
            owner_id = (await cursor.fetchone())[0]
            await StrategyDefinitionRepository(connection, owner_id=owner_id).add(composite)
        window = {
            "symbol": "BTCUSDT",
            "timeframe": "1m",
            "start": candles[0].open_time.isoformat(),
            "end": candles[-1].open_time.isoformat(),
        }
        response = await client.post(
            "/api/experiments",
            json={
                **window,
                "strategy_definition_id": str(composite.strategy_id),
                "strategy_version": 1,
                "initial_equity": 1000,
                "fees_bps": 0,
                "slippage_bps": 0,
                "persist": True,
            },
        )
        assert response.status_code == 200, response.text
        experiment_id = UUID(response.json()["id"])
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            definitions = StrategyDefinitionRepository(connection, owner_id=owner_id)
            resolved = await StrategyDefinitionResolver(definitions, registry).resolve(
                composite.strategy_id,
                1,
            )
            specs = declared_indicators(resolved)
            assert any(spec.kind == "macd" and spec.warmup == 3 for spec in specs)
            simulation = simulate(
                candles, resolved, initial_equity=1000, fees_bps=0, slippage_bps=0
            )
            assert simulation.trades
            inputs, metrics, trades = await ExperimentRepository(connection).get(
                experiment_id, owner_id=owner_id
            )
            assert metrics == evaluate(simulation, timeframe="1m")
            for stored, replayed in zip(trades, simulation.trades, strict=True):
                assert (stored.side, stored.entry_time, stored.exit_time, stored.exit_reason) == (
                    replayed.side,
                    replayed.entry_time,
                    replayed.exit_time,
                    replayed.exit_reason,
                )
                assert (
                    stored.entry_price,
                    stored.exit_price,
                    stored.quantity,
                    stored.pnl,
                    stored.fees,
                ) == pytest.approx(
                    (
                        replayed.entry_price,
                        replayed.exit_price,
                        replayed.quantity,
                        replayed.pnl,
                        replayed.fees,
                    ),
                    rel=1e-12,
                    abs=1e-12,
                )
            assert inputs.dataset_hash == dataset_hash(candles)
            trace = await trace_experiment(inputs, candles, definitions, registry)
            assert len(trace.points) == 7
            assert any("macd" in key for point in trace.points for key in point.indicators)
            assert all(point.signal.value == "HOLD" for point in trace.points[:2])
            assert any(point.signal.value == "BUY" for point in trace.points[3:])
        ranks = await client.get("/api/leaderboard", params=window)
        assert ranks.status_code == 200
        assert [UUID(row["experiment_id"]) for row in ranks.json()] == [experiment_id]
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            stored = await connection.execute(
                "SELECT experiment_id FROM leaderboard_entries WHERE experiment_id = %s",
                (experiment_id,),
            )
            assert await stored.fetchone() == (experiment_id,)
        record_property("macd_experiment", str(experiment_id))
        record_property("macd_metrics", str(asdict(metrics)))
        record_property("dataset_hash", inputs.dataset_hash)
        record_property("runtime_source_revision", inputs.code_revision)


async def run_child(run_id: UUID, action: str) -> dict[str, object]:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(Path(__file__).with_name("substitution_worker.py")),
        str(run_id),
        action,
        env={
            **os.environ,
            "DATABASE_URL": os.environ.get(
                "SEARCH_DATABASE_URL", os.environ["DATABASE_URL"]
            ),
            "LAB_WORKLOAD_ROLE": "search",
        },
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=60)
    except TimeoutError:
        process.kill()
        await process.communicate()
        raise
    assert process.returncode == 0, stderr.decode()
    return json.loads(stdout.decode())


@pytest.mark.asyncio
async def test_alternate_generator_resumes_nonzero_cursor_in_new_process(record_property) -> None:
    _, values = definitions()
    candles = macd_history()
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        for candle in candles:
            CandleRepository(connection).upsert(candle)
    inputs = search_inputs(
        values,
        start=candles[0].open_time,
        end=candles[-1].open_time,
        content_hash=dataset_hash(candles),
    )
    run_ids = []
    ordered = sorted(values, key=lambda value: value.strategy_id)
    expected_lex_members = [
        {(ordered[i].strategy_id, 1) for i in indexes}
        for indexes in ((1, 2), (0, 2), (0, 1), (0, 1, 2))
    ]
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        for value in values:
            await StrategyDefinitionRepository(connection).add(value)
        queue = PostgresJobQueue(connection)
        for algorithm in ("lexicographic_composite", "random_composite"):
            run_id = uuid4()
            run_ids.append(run_id)
            await queue.create_run(
                run_id=run_id,
                seed=42,
                inputs={
                    **inputs,
                    "algorithm_id": algorithm,
                    "algorithm_version": "1",
                    "cursor_format": "index:v1",
                },
                limits={"max_candidates": 4},
            )
            await queue.enqueue(run_id, "search_step", {})
    first = await run_child(run_ids[0], "pause")
    assert first["state"] == "paused" and first["after_cursor"] == first["tested"] == 1
    resumed = await run_child(run_ids[0], "resume")
    assert resumed["pid"] != first["pid"]
    assert resumed["before_cursor"] == 1
    assert resumed["state"] == "completed" and resumed["tested"] == 4
    random = await run_child(run_ids[1], "complete")
    assert random["state"] == "completed" and random["tested"] == 4
    results = []
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        ranks = await LeaderboardRepository(connection).entries(
            "BTCUSDT",
            "1m",
            candles[0].open_time,
            candles[-1].open_time,
            limit=100,
        )
        scores = {entry.experiment_id: entry.score for entry in ranks}
        for run_id in run_ids:
            cursor = await connection.execute(
                "SELECT candidate_index, payload, state FROM jobs "
                "WHERE run_id = %s AND job_class = 'candidate_evaluation' "
                "ORDER BY candidate_index",
                (run_id,),
            )
            rows = await cursor.fetchall()
            assert [row[0] for row in rows] == [0, 1, 2, 3]
            assert all(row[2] == "succeeded" for row in rows)
            by_members = {}
            for index, payload, _ in rows:
                if run_id == run_ids[0]:
                    assert {
                        (UUID(member["strategy_id"]), member["version"])
                        for member in payload["members"]
                    } == expected_lex_members[index]
                experiment_id = UUID(payload["outcome"]["experiment_id"])
                saved, metrics, trades = await ExperimentRepository(connection).get(experiment_id)
                key = tuple(
                    sorted(
                        (member["strategy_id"], member["version"]) for member in payload["members"]
                    )
                )
                assert saved.dataset_hash == dataset_hash(candles)
                eligible = metrics.profit_factor is not None and metrics.sharpe_ratio is not None
                assert (experiment_id in scores) == eligible
                by_members[key] = (metrics, trades, scores.get(experiment_id))
            assert len(by_members) == 4
            results.append(by_members)
    assert results[0] == results[1]
    record_property("first_process", json.dumps(first))
    record_property("resumed_process", json.dumps(resumed))
    record_property("random_process", json.dumps(random))
    record_property("matching_downstream_candidates", 4)


@pytest.mark.asyncio
async def test_second_recorded_provider_aggregation_http_payload_and_backtest_parity(
    record_property,
) -> None:
    fixture = macd_history()
    fixture.extend(
        replace(fixture[-1], open_time=fixture[0].open_time + timedelta(minutes=i)) for i in (8, 9)
    )
    expected = [
        replace(candle, open_time=fixture[0].open_time + timedelta(minutes=10 * batch + i))
        for batch in range(50)
        for i, candle in enumerate(fixture)
    ]
    rows = [
        [
            int(c.open_time.timestamp() * 1000),
            str(c.open),
            str(c.high),
            str(c.low),
            str(c.close),
            str(c.volume),
        ]
        for c in expected
    ]
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=rows, request=request),
        )
    ) as recorded_transport:
        binance = await BinanceMarketSource(recorded_transport).history(
            "BTCUSDT",
            expected[0].open_time,
            expected[-1].open_time,
        )
    alternate = [
        {
            "symbol": c.symbol,
            "timeframe": c.timeframe,
            "timestamp": c.open_time.isoformat(),
            "timestamp_unit": "iso8601",
            "open": str(c.open),
            "high": str(c.high),
            "low": str(c.low),
            "close": str(c.close),
            "volume": str(c.volume),
            "status": "final",
        }
        for c in expected
    ]
    alternate = list(reversed(alternate)) + [alternate[0]]
    second = normalize_recorded_candles(alternate)
    assert second == binance == expected
    assert dataset_hash(second) == dataset_hash(binance)
    snapshots = []
    async with httpx.AsyncClient(base_url=os.environ["API_BASE_URL"], timeout=15) as client:
        for source in (binance, second):
            with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
                updates = CandleRepository(connection).apply_live(source)
                five_minute = [c for c in updates if c.timeframe == "5m" and c.is_final]
                assert [(c.open, c.high, c.low, c.close, c.volume) for c in five_minute] == [
                    (Decimal(10), Decimal(20), Decimal(9), Decimal(19), Decimal(50)),
                    (Decimal(12), Decimal(13), Decimal(8), Decimal(9), Decimal(50)),
                ] * 50
            window = {
                "symbol": "BTCUSDT",
                "timeframe": "5m",
                "start": expected[0].open_time.isoformat(),
                "end": expected[-5].open_time.isoformat(),
            }
            chart = await client.get("/api/candles", params=window)
            assert chart.status_code == 200, chart.text
            assert len(chart.json()) == 100
            backtest = await client.post(
                "/api/experiments",
                json={
                    **window,
                    "strategy_type": "moving_average",
                    "parameters": {"fast_window": 1, "slow_window": 2},
                    "initial_equity": 1000,
                    "fees_bps": 0,
                    "slippage_bps": 0,
                    "persist": False,
                },
            )
            assert backtest.status_code == 200, backtest.text
            assert backtest.json()["trades"]
            snapshots.append((chart.json(), backtest.json()))
        assert snapshots[0] == snapshots[1]
        missing = await client.get(
            "/api/candles",
            params={
                **window,
                "end": (expected[0].open_time + timedelta(minutes=500)).isoformat(),
            },
        )
        assert missing.status_code == 400
    record_property("provider_chart_payload", json.dumps(snapshots[1][0], sort_keys=True))
    record_property("provider_backtest_payload", json.dumps(snapshots[1][1], sort_keys=True))
    record_property("provider_normalized_hash", dataset_hash(second))
