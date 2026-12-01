from __future__ import annotations

import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))
check_document = importlib.import_module("scripts.check_docs").check_document


def test_valid_local_file_anchor_and_external_links_pass(tmp_path: Path) -> None:
    target = tmp_path / "target.md"
    target.write_text("# Useful Target\n", encoding="utf-8")
    source = tmp_path / "README.md"
    source.write_text(
        "# Start Here\n\n"
        "[local](target.md#useful-target) [same-page](#start-here) "
        "[external](https://example.com/docs)\n",
        encoding="utf-8",
    )

    assert check_document(source, tmp_path) == []


def test_missing_local_target_is_reported(tmp_path: Path) -> None:
    source = tmp_path / "README.md"
    source.write_text("[missing](not-created.md)\n", encoding="utf-8")

    errors = check_document(source, tmp_path)

    assert len(errors) == 1
    assert "not-created.md" in errors[0]


def test_missing_heading_anchor_is_reported(tmp_path: Path) -> None:
    target = tmp_path / "target.md"
    target.write_text("# Existing Section\n", encoding="utf-8")
    source = tmp_path / "README.md"
    source.write_text("[broken](target.md#not-a-section)\n", encoding="utf-8")

    errors = check_document(source, tmp_path)

    assert len(errors) == 1
    assert "not-a-section" in errors[0]


def test_duplicate_heading_anchors_follow_github_suffixes(tmp_path: Path) -> None:
    target = tmp_path / "target.md"
    target.write_text("# Repeat\n\n# Repeat\n", encoding="utf-8")
    source = tmp_path / "README.md"
    source.write_text("[second](target.md#repeat-1)\n", encoding="utf-8")

    assert check_document(source, tmp_path) == []
