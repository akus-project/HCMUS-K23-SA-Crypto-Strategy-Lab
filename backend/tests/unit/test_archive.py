from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from lab.market.models import Candle


@pytest.fixture
def history():
    from lab.market.archive import END, START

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
        for index in range(int((END - START).total_seconds() / 300) + 1)
    ]


def test_accepts_complete_final_history(history):
    from lab.market.archive import validate_history

    validate_history(history)


@pytest.mark.parametrize("problem", ["gap", "duplicate", "reordered", "non-final", "symbol", "end"])
def test_rejects_invalid_history(history, problem):
    from lab.market.archive import validate_history

    if problem == "gap":
        del history[100]
    elif problem == "duplicate":
        history[100] = history[99]
    elif problem == "reordered":
        history[99], history[100] = history[100], history[99]
    elif problem == "non-final":
        history[100] = replace(history[100], is_final=False)
    elif problem == "symbol":
        history[100] = replace(history[100], symbol="ETHUSDT")
    else:
        history[-1] = replace(history[-1], open_time=history[-1].open_time + timedelta(minutes=5))
    with pytest.raises(ValueError, match="count|open time|final|identity"):
        validate_history(history)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("open", "0"),
        ("close", "-1"),
        ("high", "9"),
        ("low", "11"),
        ("volume", "-1"),
        ("open", "NaN"),
        ("close", "Infinity"),
        ("volume", "NaN"),
        ("volume", None),
    ],
)
def test_rejects_invalid_ohlcv(history, field, value):
    from lab.market.archive import validate_history

    history[100] = replace(history[100], **{field: None if value is None else Decimal(value)})
    with pytest.raises(ValueError, match="OHLCV"):
        validate_history(history)


@pytest.mark.parametrize("problem", ["checksum", "sidecar", "missing"])
def test_rejects_unverified_archive(tmp_path: Path, problem):
    from lab.market.archive import ARCHIVE_PINS, read_archive

    path = tmp_path / "BTCUSDT-5m-2026-01.zip"
    if problem != "missing":
        path.write_bytes(b"not a verified archive")
        checksum = ARCHIVE_PINS["2026-01"] if problem == "checksum" else "0" * 64
        path.with_name(path.name + ".CHECKSUM").write_text(f"{checksum}  {path.name}\n")
    with pytest.raises((ValueError, FileNotFoundError), match="checksum|CHECKSUM|No such file"):
        read_archive(path, "2026-01")
