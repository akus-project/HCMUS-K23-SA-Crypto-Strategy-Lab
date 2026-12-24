import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "prepare_history.py"


@pytest.mark.parametrize(("target", "checks"), [("format", 1), ("lint", 2), ("typecheck", 1)])
def test_preparation_command_is_in_existing_quality_targets(target, checks):
    makefile = (SCRIPT.parent.parent / "Makefile").read_text()
    section = makefile.split(f"\n{target}:\n", 1)[1].split("\n\n", 1)[0]
    assert section.count("/workspace/backend/prepare_history.py") == checks


@pytest.mark.parametrize("problem", ["checksum", "missing", "confirmation"])
def test_command_rejects_invalid_source_before_connecting(tmp_path, problem):
    from lab.market.archive import ARCHIVE_PINS

    name = "BTCUSDT-5m-2026-01.zip"
    if problem == "checksum":
        (tmp_path / name).write_bytes(b"invalid archive")
        (tmp_path / (name + ".CHECKSUM")).write_text(f"{ARCHIVE_PINS['2026-01']}  {name}\n")
    args = [sys.executable, str(SCRIPT), "--archive-dir", str(tmp_path)]
    if problem != "confirmation":
        args.append("--confirm-isolated")
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=15,
        env={**os.environ, "DATABASE_URL": "postgresql://invalid@127.0.0.1:1/unused"},
    )
    assert result.returncode != 0
    assert "OperationalError" not in result.stderr
    expected = {"checksum": "checksum", "missing": "CHECKSUM", "confirmation": "isolated"}
    assert expected[problem] in result.stderr
