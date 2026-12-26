"""Fail-fast guards against benchmark inputs that inflate capacity claims."""

from __future__ import annotations

from scripts.pre_v2_baseline import definitions, generator_trial, trace_trial


def test_generator_fixture_has_legitimate_distinct_versions() -> None:
    items = definitions(5)
    assert len(items) == 20
    assert len({(item.strategy_id, item.version) for item in items}) == 20
    assert len({(item.strategy_id, tuple(sorted(item.parameters.items()))) for item in items}) == 20
    trial = generator_trial(10_000)
    assert trial["unique"] == 10_000


def test_full_trace_does_not_change_trades_equity_or_metrics() -> None:
    for length in (120, 720):
        plain = trace_trial(length, False)
        traced = trace_trial(length, True)
        for field in ("fixture_sha256", "trades_sha256", "equity_sha256", "metrics_sha256"):
            assert plain[field] == traced[field]
        assert plain["signal_count"] == 0
        assert traced["signal_count"] == length - 1
