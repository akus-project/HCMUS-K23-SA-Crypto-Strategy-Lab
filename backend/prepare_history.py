"""Prepare only the pinned reference history in an explicitly isolated database."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import psycopg
from psycopg import Connection

from lab.backtest.experiments import dataset_hash
from lab.market.archive import CANONICAL_HASH, END, START, load_pinned_history, validate_history
from lab.market.models import Candle
from lab.market.persistence import CandleRepository


def prepare_history(connection: Connection, candles: Sequence[Candle]) -> str:
    validate_history(candles)
    expected_hash = dataset_hash(candles)
    with connection.transaction():
        # Serialize isolated preparation with other writers through verified readback.
        connection.execute("LOCK TABLE candles IN SHARE ROW EXCLUSIVE MODE")
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO candles
                    (symbol, timeframe, open_time, open, high, low, close, volume, is_final)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (symbol, timeframe, open_time) DO NOTHING
                """,
                [
                    (
                        candle.symbol,
                        candle.timeframe,
                        candle.open_time,
                        candle.open,
                        candle.high,
                        candle.low,
                        candle.close,
                        candle.volume,
                        candle.is_final,
                    )
                    for candle in candles
                ],
            )
        imported = CandleRepository(connection)._range("BTCUSDT", "5m", START, END)
        if imported != list(candles) or dataset_hash(imported) != expected_hash:
            raise ValueError("stored history conflict; preparation rolled back")
    return expected_hash


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path, required=True)
    parser.add_argument(
        "--confirm-isolated",
        action="store_true",
        help="confirm DATABASE_URL targets a disposable demo database, never a live database",
    )
    args = parser.parse_args()
    if not args.confirm_isolated:
        parser.error("--confirm-isolated is required; never prepare a live database")
    try:
        candles, archives = load_pinned_history(args.archive_dir)
        if dataset_hash(candles) != CANONICAL_HASH:
            raise ValueError("pinned canonical dataset hash mismatch")
        database_url = os.environ["DATABASE_URL"]
        with psycopg.connect(
            database_url,
            autocommit=True,
            connect_timeout=5,
            options="-c lock_timeout=5000 -c statement_timeout=120000",
        ) as connection:
            identity = prepare_history(connection, candles)
    except (ValueError, OSError) as error:
        print(f"preparation failed: {error}", file=sys.stderr)
        return 1
    except KeyError:
        print("preparation failed: DATABASE_URL is required", file=sys.stderr)
        return 1
    except psycopg.Error as error:
        print(
            f"preparation failed ({type(error).__name__}); transaction not committed",
            file=sys.stderr,
        )
        return 1
    print(
        json.dumps(
            {
                "rows": len(candles),
                "start": START.isoformat(),
                "end": END.isoformat(),
                "canonical_dataset_hash": identity,
                "archives": archives,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
