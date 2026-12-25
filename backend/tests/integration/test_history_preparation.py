import hashlib
import json
import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
import pytest

from lab.backtest.experiments import dataset_hash
from lab.market.archive import END, START
from lab.market.models import Candle
from lab.market.persistence import CandleRepository


@pytest.fixture
def history():
    # Controlled validation fixture, not Binance acceptance evidence.
    return [
        Candle(
            "BTCUSDT",
            "5m",
            START + timedelta(minutes=5 * index),
            Decimal("10"),
            Decimal("11"),
            Decimal("9"),
            Decimal("10"),
            Decimal("2"),
            True,
        )
        for index in range(25_920)
    ]


@pytest.fixture
def connection():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as connection:
        # Shadow only this session's candle table; never clear another test's data.
        connection.execute("CREATE TEMP TABLE candles (LIKE public.candles INCLUDING ALL)")
        yield connection


def test_preparation_is_repeatable_and_preserves_minute_cursor(connection, history):
    from prepare_history import prepare_history

    repository = CandleRepository(connection)
    minute = replace(history[0], timeframe="1m", open_time=datetime(2026, 12, 1, tzinfo=UTC))
    repository.upsert(minute)
    before = repository.last_closed_minute("BTCUSDT")
    for _ in range(2):
        assert prepare_history(connection, history) == dataset_hash(history)
        stored = repository.history("BTCUSDT", "5m", START, END)
        assert stored == history and len(stored) == 25_920
        assert repository.last_closed_minute("BTCUSDT") == before
    assert connection.execute("SELECT count(*) FROM candles").fetchone()[0] == 25_921


@pytest.mark.parametrize("final", [True, False])
def test_conflicting_row_rolls_back_all_new_rows(connection, history, final):
    from prepare_history import prepare_history

    conflict = replace(history[-1], close=Decimal("10.5"), is_final=final)
    CandleRepository(connection).upsert(conflict)
    with pytest.raises(ValueError, match="conflict"):
        prepare_history(connection, history)
    assert connection.execute("SELECT count(*) FROM candles").fetchone()[0] == 1
    assert CandleRepository(connection)._range("BTCUSDT", "5m", START, END) == [conflict]


def test_changed_readback_rolls_back(connection, history):
    from prepare_history import prepare_history

    connection.execute("""
        CREATE FUNCTION pg_temp.alter_write() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN NEW.volume = NEW.volume + 1; RETURN NEW; END $$;
        CREATE TRIGGER alter_write BEFORE INSERT ON candles
        FOR EACH ROW EXECUTE FUNCTION pg_temp.alter_write()
    """)
    with pytest.raises(ValueError, match="conflict"):
        prepare_history(connection, history)
    assert connection.execute("SELECT count(*) FROM candles").fetchone()[0] == 0


@pytest.mark.parametrize("problem", ["gap", "duplicate", "non-final", "OHLCV"])
def test_invalid_input_is_rejected_before_any_insert(connection, history, problem):
    from prepare_history import prepare_history

    # A trigger fails on even an attempted write, including one later rolled back.
    connection.execute("""
        CREATE FUNCTION pg_temp.reject_write() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'write attempted before validation'; END $$;
        CREATE TRIGGER reject_write BEFORE INSERT ON candles
        FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_write()
    """)
    if problem == "gap":
        del history[100]
    elif problem == "duplicate":
        history[100] = history[99]
    elif problem == "non-final":
        history[100] = replace(history[100], is_final=False)
    else:
        history[100] = replace(history[100], volume=Decimal("-1"))
    with pytest.raises(ValueError, match="count|open time|final|OHLCV"):
        prepare_history(connection, history)
    assert connection.execute("SELECT count(*) FROM candles").fetchone()[0] == 0


def test_pinned_preparation_command_preserves_cursor():
    """Run with other writers stopped in the disposable preparation workspace."""
    directory = os.environ.get("BINANCE_ARCHIVE_DIR")
    if not directory:
        pytest.skip("set BINANCE_ARCHIVE_DIR for real preparation/experiment acceptance")
    from lab.market.archive import CANONICAL_HASH

    database_url = os.environ["DATABASE_URL"]
    with psycopg.connect(database_url) as connection:
        minute_before = CandleRepository(connection).last_closed_minute("BTCUSDT")
    reports = []
    for _ in range(2):
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve().parents[2] / "prepare_history.py"),
                "--archive-dir",
                directory,
                "--confirm-isolated",
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=True,
        )
        report = json.loads(result.stdout)
        assert report["rows"] == 25_920
        assert report["canonical_dataset_hash"] == CANONICAL_HASH
        reports.append(report)
    with psycopg.connect(database_url) as connection:
        repository = CandleRepository(connection)
        minute_after = repository.last_closed_minute("BTCUSDT")
        assert minute_after == minute_before
        stored = repository.history("BTCUSDT", "5m", START, END)
        assert len(stored) == 25_920 and dataset_hash(stored) == CANONICAL_HASH
    print(
        "HISTORY_PREPARATION_IMPORTS="
        + json.dumps(
            {
                "imports": reports,
                "minute_before": str(minute_before),
                "minute_after": str(minute_after),
            },
            sort_keys=True,
        )
    )


def test_prepared_history_normal_experiment_requests():
    if not os.environ.get("BINANCE_ARCHIVE_DIR"):
        pytest.skip("set BINANCE_ARCHIVE_DIR after the preparation command acceptance")
    from lab.market.archive import CANONICAL_HASH

    with httpx.Client(base_url=os.environ["API_BASE_URL"], timeout=300) as client:
        definition = client.post(
            "/api/strategy-definitions",
            json={
                "strategy_type": "moving_average",
                "name": f"Pinned history acceptance {uuid4()}",
                "parameters": {"fast_window": 8, "slow_window": 21},
            },
        )
        assert definition.status_code == 201, definition.text
        body = {
            "strategy_definition_id": definition.json()["strategy_id"],
            "strategy_version": 1,
            "symbol": "BTCUSDT",
            "timeframe": "5m",
            "start": START.isoformat(),
            "end": END.isoformat(),
            "initial_equity": 10000,
            "fees_bps": 2,
            "slippage_bps": 1,
            "seed": 42,
        }
        incomplete = client.post(
            "/api/experiments",
            json={
                **body,
                "end": (END + timedelta(minutes=5)).isoformat(),
            },
        )
        assert incomplete.status_code == 400, incomplete.text
        assert "missing" in incomplete.json()["detail"]
        requests = [
            {
                "range": "incomplete",
                "status": 400,
                "response": incomplete.json(),
                "seconds": incomplete.elapsed.total_seconds(),
            }
        ]
        full_trades = None
        for name, end in [
            ("short", START + timedelta(hours=23, minutes=55)),
            ("full", END),
            ("full-repeat", END),
        ]:
            payload = {**body, "end": end.isoformat()}
            response = client.post("/api/experiments", json=payload)
            assert response.status_code == 200, response.text
            detail = client.get(f"/api/experiments/{response.json()['id']}")
            assert detail.status_code == 200, detail.text
            assert detail.json()["inputs"]["strategy_version"] == 1
            assert (
                detail.json()["inputs"]["strategy_definition_id"] == body["strategy_definition_id"]
            )
            assert detail.json()["inputs"]["seed"] == 42
            assert detail.json()["metrics"] == response.json()["metrics"]
            assert client.get(f"/api/experiments/{response.json()['id']}").json() == detail.json()
            trades = client.get(f"/api/experiments/{response.json()['id']}/trades")
            assert trades.status_code == 200, trades.text
            if name == "full":
                full_trades = trades.json()
            elif name == "full-repeat":
                assert trades.json() == full_trades
                assert response.json()["id"] != requests[-1]["response"]["id"]
                assert response.json()["metrics"] == requests[-1]["response"]["metrics"]
                assert detail.json()["inputs"] == requests[-1]["detail"]["inputs"]
            requests.append(
                {
                    "range": name,
                    "status": response.status_code,
                    "request": payload,
                    "response": response.json(),
                    "detail": detail.json(),
                    "seconds": response.elapsed.total_seconds(),
                    "trades": len(trades.json()),
                    "ordered_trades_sha256": hashlib.sha256(
                        json.dumps(
                            trades.json(),
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode()
                    ).hexdigest(),
                }
            )
            print("HISTORY_PREPARATION_REQUEST=" + json.dumps(requests[-1]), flush=True)
        assert requests[-1]["response"]["dataset_hash"] == CANONICAL_HASH
    print(
        "HISTORY_PREPARATION_REQUESTS="
        + json.dumps(
            {
                "requests": requests,
            },
            sort_keys=True,
        )
    )
