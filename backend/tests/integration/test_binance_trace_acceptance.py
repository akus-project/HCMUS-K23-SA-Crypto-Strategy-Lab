from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import os
import time
import zipfile
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import psycopg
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
from lab.backtest.trace import trace_experiment
from lab.leaderboard.persistence import LeaderboardRepository
from lab.market.models import Candle
from lab.market.persistence import CandleRepository
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.builtins import MovingAverageStrategy
from lab.strategy.persistence import StrategyDefinitionRepository

_ARCHIVE_PINS = {
    "2026-01": "0b95c0dd7a22e374604527581a896930058e6d5426e55d34c9ec3e118a6b979e",
    "2026-02": "329314be85423f40b4ddcc77bde1c78c71bd8a7ff5915f342bf972b949e71e34",
    "2026-03": "e4a615e1558cd80acff53593a4659d3addc933bdbed1149ed252b8588aaccb3c",
}
_MONTH_ROWS = {"2026-01": 8_928, "2026-02": 8_064, "2026-03": 8_928}
_START = datetime(2026, 1, 1, tzinfo=UTC)
_END = datetime(2026, 3, 31, 23, 55, tzinfo=UTC)
_INTERVAL = timedelta(minutes=5)


def _read_archive(path: Path, month: str) -> tuple[list[Candle], dict[str, object]]:
    expected_name = f"BTCUSDT-5m-{month}.zip"
    assert path.name == expected_name
    sidecar_path = path.with_name(f"{expected_name}.CHECKSUM")
    sidecar = sidecar_path.read_text(encoding="ascii").strip().split()
    assert len(sidecar) == 2
    assert sidecar[0].lower() == _ARCHIVE_PINS[month]
    assert sidecar[1] == expected_name

    digest = hashlib.sha256()
    with path.open("rb") as archive_file:
        for block in iter(lambda: archive_file.read(1024 * 1024), b""):
            digest.update(block)
    assert digest.hexdigest() == _ARCHIVE_PINS[month]

    candles: list[Candle] = []
    with zipfile.ZipFile(path) as archive:
        csv_names = [name for name in archive.namelist() if name.endswith(".csv")]
        assert csv_names == [expected_name.removesuffix(".zip") + ".csv"]
        with archive.open(csv_names[0]) as raw_csv:
            text_csv = io.TextIOWrapper(raw_csv, encoding="utf-8", newline="")
            for row_number, row in enumerate(csv.reader(text_csv), start=1):
                assert len(row) == 12, f"{expected_name} row {row_number}: expected 12 columns"
                open_us, open_value, high_value, low_value, close_value, volume_value = row[:6]
                open_us = int(open_us)
                close_us = int(row[6])
                open_time = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=open_us)
                expected_open = _START + timedelta(
                    minutes=sum(_MONTH_ROWS[prior] for prior in _MONTH_ROWS if prior < month) * 5
                    + (row_number - 1) * 5
                )
                assert open_time == expected_open, (
                    f"{expected_name} row {row_number}: unexpected open time {open_time}"
                )
                assert close_us == open_us + 299_999_999

                open_price = Decimal(open_value)
                high = Decimal(high_value)
                low = Decimal(low_value)
                close = Decimal(close_value)
                volume = Decimal(volume_value)
                assert min(open_price, high, low, close) > 0
                assert high >= max(open_price, close)
                assert low <= min(open_price, close)
                assert high >= low
                assert volume >= 0

                candles.append(
                    Candle(
                        "BTCUSDT",
                        "5m",
                        open_time,
                        open_price,
                        high,
                        low,
                        close,
                        volume,
                        True,
                    )
                )

    assert len(candles) == _MONTH_ROWS[month]
    return candles, {
        "archive": expected_name,
        "archive_sha256": digest.hexdigest(),
        "sidecar": sidecar_path.name,
        "sidecar_sha256": hashlib.sha256(sidecar_path.read_bytes()).hexdigest(),
        "rows": len(candles),
    }


def _load_pinned_history(directory: Path) -> tuple[list[Candle], list[dict[str, object]]]:
    monthly: list[Candle] = []
    archive_metrics: list[dict[str, object]] = []
    for month in _ARCHIVE_PINS:
        candles, metrics = _read_archive(directory / f"BTCUSDT-5m-{month}.zip", month)
        monthly.extend(candles)
        archive_metrics.append(metrics)

    assert len(monthly) == 25_920
    assert monthly[0].open_time == _START
    assert monthly[-1].open_time == _END
    assert all(
        current.open_time - previous.open_time == _INTERVAL
        for previous, current in zip(monthly, monthly[1:], strict=False)
    )
    assert all(candle.symbol == "BTCUSDT" and candle.timeframe == "5m" for candle in monthly)
    assert all(candle.is_final for candle in monthly)
    return monthly, archive_metrics


def _candle_from_page(value: dict[str, object]) -> Candle:
    open_time = value["open_time"]
    assert isinstance(open_time, str)
    return Candle(
        str(value["symbol"]),
        str(value["timeframe"]),
        _utc_datetime(open_time),
        Decimal(str(value["open"])),
        Decimal(str(value["high"])),
        Decimal(str(value["low"])),
        Decimal(str(value["close"])),
        Decimal(str(value["volume"])) if value["volume"] is not None else None,
        bool(value["is_final"]),
    )


def _utc_datetime(value: object) -> datetime:
    assert isinstance(value, str)
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


@pytest.mark.asyncio
async def test_pinned_binance_90_day_trace_acceptance() -> None:
    archive_dir = os.environ.get("BINANCE_ARCHIVE_DIR")
    if not archive_dir:
        pytest.skip("set BINANCE_ARCHIVE_DIR to run the isolated real-data acceptance")

    candles, archive_metrics = _load_pinned_history(Path(archive_dir))
    expected_hash = dataset_hash(candles)
    database_url = os.environ["DATABASE_URL"]
    api_base_url = os.environ["API_BASE_URL"].rstrip("/")

    with psycopg.connect(database_url) as connection:
        existing = connection.execute(
            """
            SELECT count(*) FROM candles
            WHERE symbol = 'BTCUSDT' AND timeframe = '5m'
              AND open_time >= %s AND open_time <= %s
            """,
            (_START, _END),
        ).fetchone()[0]
        assert existing == 0, "acceptance requires a fresh disposable database"
        database_bytes_before = connection.execute(
            "SELECT pg_database_size(current_database())"
        ).fetchone()[0]
        insert_started = time.perf_counter()
        repository = CandleRepository(connection)
        for candle in candles:
            repository.upsert(candle)
        insert_seconds = time.perf_counter() - insert_started
        readback_started = time.perf_counter()
        imported = repository.history("BTCUSDT", "5m", _START, _END)
        readback_seconds = time.perf_counter() - readback_started
        assert imported == candles
        assert dataset_hash(imported) == expected_hash
    with psycopg.connect(database_url) as connection:
        database_bytes_after_import = connection.execute(
            "SELECT pg_database_size(current_database())"
        ).fetchone()[0]

    registry = create_default_registry()
    strategy_id = uuid4()
    definition = StrategyDefinition(
        strategy_id,
        1,
        "moving_average",
        "Binance 90-day acceptance",
        "trend",
        {"fast_window": 8, "slow_window": 21},
        registry.parameter_schema("moving_average"),
    )
    async with await AsyncConnection.connect(database_url) as connection:
        await StrategyDefinitionRepository(connection).add(definition)
    experiment_inputs = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="5m",
        dataset_start=_START,
        dataset_end=_END,
        dataset_hash=expected_hash,
        strategy_definition_id=strategy_id,
        strategy_version=1,
        parameters=definition.parameters,
        initial_equity=10_000,
        fees_bps=2,
        slippage_bps=1,
        seed=120026,
        engine_version=ENGINE_VERSION,
        code_revision=source_revision(),
    )
    experiment_simulation_started = time.perf_counter()
    experiment_result = simulate(
        imported,
        MovingAverageStrategy(8, 21),
        initial_equity=experiment_inputs.initial_equity,
        fees_bps=experiment_inputs.fees_bps,
        slippage_bps=experiment_inputs.slippage_bps,
        on_signal=lambda *_: None,
    )
    experiment_simulation_seconds = time.perf_counter() - experiment_simulation_started
    persistence_started = time.perf_counter()
    async with await AsyncConnection.connect(database_url) as connection:
        experiment_id = await ExperimentRepository(connection).add(
            experiment_inputs,
            experiment_result,
            evaluate(experiment_result, timeframe="5m"),
        )
        await LeaderboardRepository(connection).refresh_context(
            experiment_inputs.symbol,
            experiment_inputs.timeframe,
            experiment_inputs.dataset_start,
            experiment_inputs.dataset_end,
        )
    experiment_persistence_seconds = time.perf_counter() - persistence_started
    request_metrics: dict[str, list[dict[str, object]]] = {}

    def record_request(route: str, response: httpx.Response, elapsed_seconds: float) -> None:
        request_metrics.setdefault(route, []).append(
            {
                "status": response.status_code,
                "bytes": len(response.content),
                "seconds": elapsed_seconds,
            }
        )

    async with httpx.AsyncClient(base_url=api_base_url, timeout=120) as client:
        started = time.perf_counter()
        detail_response = await client.get(f"/api/experiments/{experiment_id}")
        record_request(
            "GET /api/experiments/{id}",
            detail_response,
            time.perf_counter() - started,
        )
        assert detail_response.status_code == 200, detail_response.text
        inputs = detail_response.json()["inputs"]
        assert _utc_datetime(inputs["dataset_start"]) == _START
        assert _utc_datetime(inputs["dataset_end"]) == _END
        assert inputs["strategy_definition_id"] == str(strategy_id)
        assert inputs["strategy_version"] == 1
        assert inputs["engine_version"] == ENGINE_VERSION
        assert inputs["parameters"] == {"fast_window": 8, "slow_window": 21}

        async with await AsyncConnection.connect(database_url) as connection:
            experiment_inputs, _, _ = await ExperimentRepository(connection).get(experiment_id)
            replay_started = time.perf_counter()
            replay = await trace_experiment(
                experiment_inputs,
                imported,
                StrategyDefinitionRepository(connection),
                registry,
            )
            standalone_replay_seconds = time.perf_counter() - replay_started
        assert len(replay.points) == 25_919
        assert replay.points[-1].candle_open_time == _END - _INTERVAL

        started = time.perf_counter()
        enqueue_response = await client.post(f"/api/experiments/{experiment_id}/trace")
        record_request(
            "POST /api/experiments/{id}/trace",
            enqueue_response,
            time.perf_counter() - started,
        )
        assert enqueue_response.status_code == 202, enqueue_response.text
        assert enqueue_response.json()["status"] == "pending"
        job_id = UUID(enqueue_response.json()["job_id"])
        trace_started = time.perf_counter()
        first_staging_seconds: float | None = None
        status_polls = 0
        status_body: dict[str, object] | None = None
        async with await AsyncConnection.connect(database_url) as connection:
            while time.perf_counter() - trace_started < 70:
                poll_started = time.perf_counter()
                status_response = await client.get(f"/api/experiments/{experiment_id}/trace")
                poll_seconds = time.perf_counter() - poll_started
                record_request(
                    "GET /api/experiments/{id}/trace",
                    status_response,
                    poll_seconds,
                )
                status_polls += 1
                assert status_response.status_code in (200, 202), status_response.text
                status_body = status_response.json()
                if status_body["status"] != "pending":
                    break
                cursor = await connection.execute(
                    "SELECT count(*) FROM trace_staging_pages WHERE job_id = %s",
                    (job_id,),
                )
                if first_staging_seconds is None and (await cursor.fetchone())[0] > 0:
                    first_staging_seconds = time.perf_counter() - trace_started
                await asyncio.sleep(0.1)
        assert status_body is not None
        assert status_body["status"] == "available", json.dumps(status_body, sort_keys=True)
        assert status_body["page_size"] == 1_024
        assert status_body["page_count"] == 26
        assert status_body["point_count"] == 25_919
        assert status_body["dataset_hash"] == expected_hash
        worker_total_seconds = time.perf_counter() - trace_started

        pages: list[dict[str, object]] = []
        round_trip_candles: list[Candle] = []
        round_trip_points: list[dict[str, object]] = []
        page_seconds: list[float] = []
        for page_index in range(26):
            started = time.perf_counter()
            page_response = await client.get(
                f"/api/experiments/{experiment_id}/trace/pages/{page_index}"
            )
            elapsed = time.perf_counter() - started
            page_seconds.append(elapsed)
            record_request(
                "GET /api/experiments/{id}/trace/pages/{page_index}",
                page_response,
                elapsed,
            )
            assert page_response.status_code == 200, page_response.text
            page = page_response.json()
            assert page["experiment_id"] == str(experiment_id)
            assert page["dataset_hash"] == expected_hash
            assert page["page_index"] == page_index
            assert page["page_count"] == 26
            expected_page_size = 320 if page_index == 25 else 1_024
            assert len(page["candles"]) == expected_page_size
            assert all(
                isinstance(candle[field], (int, float))
                for candle in page["candles"]
                for field in ("open", "high", "low", "close")
            )
            assert all(
                candle["volume"] is None or isinstance(candle["volume"], (int, float))
                for candle in page["candles"]
            )
            round_trip_candles.extend(_candle_from_page(value) for value in page["candles"])
            round_trip_points.extend(page["points"])
            pages.append(page)

        assert round_trip_candles == imported
        assert len(round_trip_points) == 25_919
        assert _utc_datetime(round_trip_points[-1]["candle_open_time"]) == (_END - _INTERVAL)
        assert all(_utc_datetime(point["candle_open_time"]) != _END for point in round_trip_points)
        reread_started = time.perf_counter()
        reread = await client.get(f"/api/experiments/{experiment_id}/trace/pages/0")
        record_request(
            "GET /api/experiments/{id}/trace/pages/{page_index} (immutability reread)",
            reread,
            time.perf_counter() - reread_started,
        )
        assert reread.status_code == 200
        assert reread.json() == pages[0]

    with psycopg.connect(database_url) as connection:
        database_bytes_after_trace = connection.execute(
            "SELECT pg_database_size(current_database())"
        ).fetchone()[0]
        trace_relation_bytes = connection.execute(
            """
            SELECT sum(pg_total_relation_size(name::regclass))
            FROM unnest(ARRAY[
                'trace_artifacts', 'trace_candle_pages', 'trace_point_pages'
            ]) AS name
            """
        ).fetchone()[0]
        artifact_payload_bytes = connection.execute(
            "SELECT payload_bytes FROM trace_artifacts WHERE experiment_id = %s",
            (experiment_id,),
        ).fetchone()[0]

    metrics = {
        "archives": archive_metrics,
        "canonical_dataset_hash": expected_hash,
        "row_count": len(imported),
        "first_open_time": imported[0].open_time.isoformat(),
        "last_open_time": imported[-1].open_time.isoformat(),
        "monthly_row_counts": _MONTH_ROWS,
        "experiment_id": str(experiment_id),
        "strategy_id": str(strategy_id),
        "experiment_creation": {
            "method": "ExperimentRepository.add",
            "engine_simulation_seconds": experiment_simulation_seconds,
            "persistence_seconds": experiment_persistence_seconds,
        },
        "point_count": len(round_trip_points),
        "page_count": len(pages),
        "page_sizes": [len(page["candles"]) for page in pages],
        "api_requests": request_metrics,
        "page_fetch_seconds": {
            "first_page": page_seconds[0],
            "last_page": page_seconds[-1],
            "total_all_pages": sum(page_seconds),
            "max_page": max(page_seconds),
        },
        "status_polls": status_polls,
        "standalone_engine_replay_seconds": standalone_replay_seconds,
        "worker_enqueue_to_available_seconds": worker_total_seconds,
        "worker_first_staging_page_seconds": first_staging_seconds,
        "worker_staging_and_publish_seconds": (
            worker_total_seconds - first_staging_seconds
            if first_staging_seconds is not None
            else None
        ),
        "candle_insert_seconds": insert_seconds,
        "candle_readback_seconds": readback_seconds,
        "database_bytes_before_import": database_bytes_before,
        "database_bytes_after_import": database_bytes_after_import,
        "database_bytes_after_trace": database_bytes_after_trace,
        "trace_relation_bytes_after_trace": (
            int(trace_relation_bytes) if trace_relation_bytes is not None else None
        ),
        "trace_artifact_payload_bytes": artifact_payload_bytes,
    }
    print("BINANCE_TRACE_ACCEPTANCE=" + json.dumps(metrics, sort_keys=True))
