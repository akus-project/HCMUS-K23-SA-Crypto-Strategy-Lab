from __future__ import annotations

import pytest

from lab import config


@pytest.mark.parametrize("raw", ["0", "5", "not-an-integer", "1.5"])
def test_parallel_window_rejects_unbounded_or_invalid_values(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    monkeypatch.setenv("SEARCH_CANDIDATE_WINDOW", raw)
    with pytest.raises(config.ConfigurationError, match="SEARCH_CANDIDATE_WINDOW"):
        config.search_candidate_window()


def test_unset_window_keeps_legacy_serial_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEARCH_CANDIDATE_WINDOW", raising=False)
    assert config.search_candidate_window() is None


@pytest.mark.parametrize("raw", ["1", "4"])
def test_parallel_window_pins_explicit_values(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    monkeypatch.setenv("SEARCH_CANDIDATE_WINDOW", raw)
    assert config.search_candidate_window() == int(raw)


@pytest.mark.parametrize("raw", ["0", "9", "not-an-integer"])
def test_global_active_evaluations_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    monkeypatch.setenv("SEARCH_GLOBAL_ACTIVE_EVALUATIONS", raw)
    with pytest.raises(config.ConfigurationError, match="SEARCH_GLOBAL_ACTIVE_EVALUATIONS"):
        config.search_global_active_evaluations()


def test_global_active_evaluations_defaults_to_eight(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEARCH_GLOBAL_ACTIVE_EVALUATIONS", raising=False)
    assert config.search_global_active_evaluations() == 8
