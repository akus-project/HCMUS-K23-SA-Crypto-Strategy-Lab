"""Validation of the pinned Binance BTCUSDT 5m January–March 2026 archives."""

from __future__ import annotations

import csv
import hashlib
import io
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from lab.market.models import Candle

ARCHIVE_PINS = {
    "2026-01": "0b95c0dd7a22e374604527581a896930058e6d5426e55d34c9ec3e118a6b979e",
    "2026-02": "329314be85423f40b4ddcc77bde1c78c71bd8a7ff5915f342bf972b949e71e34",
    "2026-03": "e4a615e1558cd80acff53593a4659d3addc933bdbed1149ed252b8588aaccb3c",
}
MONTH_ROWS = {"2026-01": 8_928, "2026-02": 8_064, "2026-03": 8_928}
START = datetime(2026, 1, 1, tzinfo=UTC)
END = datetime(2026, 3, 31, 23, 55, tzinfo=UTC)
INTERVAL = timedelta(minutes=5)
CANONICAL_HASH = "60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b"


def _validate_candle(candle: Candle, expected_open: datetime) -> None:
    if candle.symbol != "BTCUSDT" or candle.timeframe != "5m":
        raise ValueError("unexpected candle identity")
    if candle.open_time.tzinfo != UTC or candle.open_time != expected_open:
        raise ValueError(f"unexpected open time: {candle.open_time}; expected {expected_open}")
    if not candle.is_final:
        raise ValueError(f"non-final candle at {expected_open}")
    prices = (candle.open, candle.high, candle.low, candle.close)
    if (
        not all(value.is_finite() and value > 0 for value in prices)
        or candle.volume is None
        or not candle.volume.is_finite()
        or candle.volume < 0
        or candle.high < max(candle.open, candle.close)
        or candle.low > min(candle.open, candle.close)
        or candle.high < candle.low
    ):
        raise ValueError(f"invalid OHLCV at {expected_open}")


def validate_history(candles: Sequence[Candle]) -> None:
    if len(candles) != 25_920:
        raise ValueError(f"unexpected candle count: {len(candles)}; expected 25920")
    for index, candle in enumerate(candles):
        _validate_candle(candle, START + index * INTERVAL)


def read_archive(path: Path, month: str) -> tuple[list[Candle], dict[str, object]]:
    expected_name = f"BTCUSDT-5m-{month}.zip"
    if path.name != expected_name:
        raise ValueError(f"expected archive {expected_name}")
    sidecar_path = path.with_name(f"{expected_name}.CHECKSUM")
    sidecar = sidecar_path.read_text(encoding="ascii").strip().split()
    if len(sidecar) != 2 or sidecar[0].lower() != ARCHIVE_PINS[month]:
        raise ValueError(f"{expected_name}: invalid pinned sidecar checksum")
    if sidecar[1] != expected_name:
        raise ValueError(f"{expected_name}: invalid sidecar filename")
    with path.open("rb") as archive_file:
        digest = hashlib.file_digest(archive_file, "sha256").hexdigest()
        if digest != ARCHIVE_PINS[month]:
            raise ValueError(f"{expected_name}: archive checksum mismatch")
        archive_file.seek(0)
        candles: list[Candle] = []
        with zipfile.ZipFile(archive_file) as archive:
            csv_names = [name for name in archive.namelist() if name.endswith(".csv")]
            if csv_names != [expected_name.removesuffix(".zip") + ".csv"]:
                raise ValueError(f"{expected_name}: unexpected CSV members")
            with archive.open(csv_names[0]) as raw_csv:
                text_csv = io.TextIOWrapper(raw_csv, encoding="utf-8", newline="")
                for row_number, row in enumerate(csv.reader(text_csv), start=1):
                    if len(row) != 12:
                        raise ValueError(f"{expected_name} row {row_number}: expected 12 columns")
                    open_us = int(row[0])
                    expected_open = datetime.fromisoformat(month + "-01").replace(tzinfo=UTC)
                    expected_open += (row_number - 1) * INTERVAL
                    open_price, high, low, close, volume = (Decimal(value) for value in row[1:6])
                    candle = Candle(
                        "BTCUSDT",
                        "5m",
                        datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=open_us),
                        open_price,
                        high,
                        low,
                        close,
                        volume,
                        True,
                    )
                    _validate_candle(candle, expected_open)
                    if int(row[6]) != open_us + 299_999_999:
                        raise ValueError(f"{expected_name} row {row_number}: invalid close time")
                    candles.append(candle)
    if len(candles) != MONTH_ROWS[month]:
        raise ValueError(f"{expected_name}: unexpected candle count")
    return candles, {
        "archive": expected_name,
        "archive_sha256": digest,
        "sidecar": sidecar_path.name,
        "sidecar_sha256": hashlib.sha256(sidecar_path.read_bytes()).hexdigest(),
        "rows": len(candles),
    }


def load_pinned_history(directory: Path) -> tuple[list[Candle], list[dict[str, object]]]:
    monthly: list[Candle] = []
    archive_metrics: list[dict[str, object]] = []
    for month in ARCHIVE_PINS:
        candles, metrics = read_archive(directory / f"BTCUSDT-5m-{month}.zip", month)
        monthly.extend(candles)
        archive_metrics.append(metrics)
    validate_history(monthly)
    return monthly, archive_metrics
