"""Fail-fast guards against benchmark inputs that inflate capacity claims."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import httpx
import pytest
from scripts.pre_v2_baseline import (
    definitions,
    generator_trial,
    history,
    select_historical_range,
    trace_scenarios,
    trace_trial,
)
from scripts.pre_v2_followup import (
    ACTIVE_WAIT_SQL,
    container_names,
    parse_stats,
    scenarios,
    selected_scenarios,
    validate_trials,
    wait_occupancy_seconds,
)
from scripts.pre_v2_latency import probe, request_window
from scripts.pre_v2_search import search_request, timed_get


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
        assert plain["warmup_signal_count"] == traced["warmup_signal_count"] == length - 1
        assert plain["peak_process_rss_bytes"] > 0
        assert traced["peak_process_rss_bytes"] > 0


def test_historical_range_uses_only_complete_final_5m_prefix() -> None:
    base = history(3)
    candles = [
        replace(candle, timeframe="5m", open_time=base[0].open_time + timedelta(minutes=5 * i))
        for i, candle in enumerate(base)
    ]
    selected = select_historical_range(candles, 2)
    assert [candle.open_time for candle in selected] == [
        base[0].open_time,
        base[0].open_time + timedelta(minutes=5),
    ]
    assert selected[-1].open_time < candles[-1].open_time
    with pytest.raises(ValueError, match="available"):
        select_historical_range(candles, 4)
    with pytest.raises(ValueError, match="final"):
        select_historical_range([candles[0], replace(candles[1], is_final=False)], 2)
    with pytest.raises(ValueError, match="contiguous"):
        select_historical_range([candles[0], candles[2]], 2)


def test_trace_trial_preserves_pinned_5m_input_across_modes() -> None:
    base = history(120)
    candles = [
        replace(candle, timeframe="5m", open_time=base[0].open_time + timedelta(minutes=5 * i))
        for i, candle in enumerate(base)
    ]
    plain = trace_trial(120, False, candles=candles)
    traced = trace_trial(120, True, candles=candles)
    assert plain["fixture_sha256"] == traced["fixture_sha256"]
    assert plain["trades_sha256"] == traced["trades_sha256"]
    assert plain["metrics_sha256"] == traced["metrics_sha256"]
    assert traced["signal_count"] == 119


def test_search_request_scopes_historical_5m_range_without_future_candles() -> None:
    base = history(3)
    candles = [
        replace(candle, timeframe="5m", open_time=base[0].open_time + timedelta(minutes=5 * i))
        for i, candle in enumerate(base)
    ]
    request = search_request(select_historical_range(candles, 2), [], 11)
    assert request["timeframe"] == "5m"
    assert request["start"] == "2026-01-01T00:00:00+00:00"
    assert request["end"] == "2026-01-01T00:05:00+00:00"
    assert request["max_candidates"] == 11


def test_packaged_latency_probe_scopes_archived_5m_window() -> None:
    base = history(2)
    candles = [
        replace(candle, timeframe="5m", open_time=base[0].open_time + timedelta(minutes=5 * i))
        for i, candle in enumerate(base)
    ]
    assert request_window(candles) == {
        "symbol": "BTCUSDT",
        "timeframe": "5m",
        "start": "2026-01-01T00:00:00+00:00",
        "end": "2026-01-01T00:05:00+00:00",
    }


@pytest.mark.asyncio
async def test_search_probe_records_http_failure_instead_of_losing_trial() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, request=request)

    samples: list[float] = []
    errors: list[dict[str, object]] = []
    async with httpx.AsyncClient(
        base_url="http://api:8000", transport=httpx.MockTransport(respond)
    ) as client:
        await timed_get(client, "/api/leaderboard", samples, errors)
    assert len(samples) == 1
    assert errors == [{"route": "/api/leaderboard", "status": 503}]


@pytest.mark.asyncio
async def test_historical_latency_probe_retains_failed_read_sample() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, request=request)

    durations: list[float] = []
    failures: list[dict[str, object]] = []
    async with httpx.AsyncClient(
        base_url="http://api:8000", transport=httpx.MockTransport(respond)
    ) as client:
        await probe(client, "/api/candles", durations, failures)
    assert len(durations) == 1
    assert failures == [{"route": "/api/candles", "status": 503}]


def test_trace_scenarios_can_select_one_fresh_process_variant() -> None:
    assert [name for name, _ in trace_scenarios(720, True)] == ["range-720-trace"]
    assert len(trace_scenarios(None, None)) == 6


def test_isolated_single_trial_requires_explicit_coordinator() -> None:
    with pytest.raises(ValueError, match="three"):
        validate_trials(1, isolated=False)
    validate_trials(1, isolated=True)
    with pytest.raises(ValueError, match="exactly one"):
        validate_trials(3, isolated=True)


def test_resource_samples_parse_real_docker_units_and_cpu() -> None:
    sample = parse_stats(
        "csl64-pre-v2-20261226-worker-1",
        "83.42%",
        "104.3MiB / 512MiB",
    )
    assert sample == {
        "name": "csl64-pre-v2-20261226-worker-1",
        "cpu_percent": 83.42,
        "cgroup_used_bytes": 109366476,
        "limit_bytes": 536870912,
    }


def test_followup_covers_balanced_worker_and_run_scenarios() -> None:
    assert len(scenarios()) == 12
    assert {(workers, runs) for workers, runs, _, _ in scenarios()} == {
        (1, 1),
        (1, 2),
        (3, 1),
        (3, 2),
    }
    assert all(deadline > 0 for _, _, _, deadline in scenarios())
    assert selected_scenarios([1000], [2]) == [
        (1, 2, 1000, 900),
        (3, 2, 1000, 900),
    ]


def test_resource_sampler_targets_only_running_worker_containers() -> None:
    assert container_names(1) == [
        "csl64-pre-v2-20261226-api-1",
        "csl64-pre-v2-20261226-db-1",
        "csl64-pre-v2-20261226-worker-1",
    ]
    assert len(container_names(3)) == 5


def test_sampled_database_wait_time_integrates_occupancy_not_counts() -> None:
    samples = [(0.0, 0), (0.5, 1), (1.0, 1), (1.5, 0)]
    assert wait_occupancy_seconds(samples) == 1.0


def test_database_wait_probe_excludes_idle_and_own_observer() -> None:
    assert "state = 'active'" in ACTIVE_WAIT_SQL
    assert "pid <> pg_backend_pid()" in ACTIVE_WAIT_SQL
