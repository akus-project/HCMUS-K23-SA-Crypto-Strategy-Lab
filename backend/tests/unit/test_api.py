import asyncio

import httpx
import pytest

from lab import api
from lab.api import app


@pytest.mark.asyncio
async def test_search_preflight_hashes_off_loop_before_queue_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed_loop: list[bool] = []

    def hash_history(_candles: object) -> str:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            observed_loop.append(False)
        else:
            observed_loop.append(True)
        raise ValueError("hash preflight reached before queue persistence")

    monkeypatch.setattr(api, "_load_history", lambda *args: [])
    monkeypatch.setattr(api, "dataset_hash", hash_history)
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused.invalid/unused")

    async def unavailable_connection(*args: object, **kwargs: object) -> None:
        raise ValueError("queue accessed before hash validation")

    monkeypatch.setattr(api.AsyncConnection, "connect", unavailable_connection)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/search-runs",
            json={
                "strategy_versions": [
                    {"strategy_id": "00000000-0000-0000-0000-000000000001", "version": 1},
                    {"strategy_id": "00000000-0000-0000-0000-000000000002", "version": 1},
                ],
                "symbol": "BTCUSDT",
                "timeframe": "5m",
                "start": "2026-01-01T00:00:00Z",
                "end": "2026-03-31T23:55:00Z",
                "seed": 42,
                "initial_equity": 10000,
                "fees_bps": 10,
                "slippage_bps": 5,
                "max_candidates": 11,
            },
        )
    assert response.status_code == 400
    assert response.json()["detail"] == "hash preflight reached before queue persistence"
    assert observed_loop == [False]


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/api/news", "/api/sentiment", "/api/sentiment/distribution"])
async def test_news_reads_report_database_failure_without_fabricated_data(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(path, params={"coin": "BTCUSDT"})
    assert response.status_code == 503
    assert response.json() == {"detail": "news service unavailable"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/news", {"coin": "XRPUSDT"}),
        ("/api/news", {"limit": 0}),
        ("/api/news", {"limit": 101}),
        ("/api/news", {"window": 0}),
        ("/api/news", {"window": -1}),
        ("/api/sentiment", {"window": 0}),
        ("/api/sentiment/distribution", {"window": -1}),
    ],
)
async def test_news_reads_validate_the_requested_context_before_database_access(
    path: str, params: dict[str, object]
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(path, params=params)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_health_endpoint_reports_process_liveness() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_readiness_does_not_report_ready_without_database_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}


@pytest.mark.asyncio
async def test_metrics_reports_unavailable_without_database_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/metrics")

    assert response.status_code == 503
    assert "csl_queue_jobs" not in response.text


@pytest.mark.asyncio
async def test_strategy_catalog_exposes_registered_parameter_schemas() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/strategies")

    assert response.status_code == 200
    strategies = response.json()["strategies"]
    expected_parameters = {
        "moving_average": {"fast_window", "slow_window"},
        "rsi": {"period", "oversold", "overbought"},
        "bollinger_bands": {"period", "standard_deviations"},
        "support_resistance": {"lookback"},
        "macd": {"fast_period", "slow_period", "signal_period"},
        "sentiment": {"positive_threshold", "negative_threshold"},
    }
    assert [strategy["id"] for strategy in strategies] == list(expected_parameters)
    for strategy in strategies:
        schema = strategy["parameter_schema"]
        assert schema["type"] == "object"
        assert set(schema["properties"]) == expected_parameters[strategy["id"]]


@pytest.mark.asyncio
async def test_historical_candle_api_rejects_unsupported_scope_before_database() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/candles",
            params={
                "symbol": "XRPUSDT",
                "timeframe": "5m",
                "start": "2026-01-01T00:00:00Z",
                "end": "2026-01-01T00:05:00Z",
            },
        )
    assert response.status_code == 400
    assert "symbol" in response.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("limits", "seed", "status", "detail"),
    [
        ({}, 17, 400, "stop condition"),
        ({"max_candidates": 2}, 17, 503, "search service unavailable"),
        ({"max_candidates": 2}, 2**31, 422, None),
    ],
)
async def test_search_run_api_validates_bounds_and_reports_unavailable_database(
    monkeypatch: pytest.MonkeyPatch,
    limits: dict[str, int],
    seed: int,
    status: int,
    detail: str | None,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/search-runs",
            json={
                "strategy_versions": [
                    {"strategy_id": "00000000-0000-0000-0000-000000000001", "version": 1},
                    {"strategy_id": "00000000-0000-0000-0000-000000000002", "version": 1},
                ],
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": "2026-01-01T00:00:00Z",
                "end": "2026-01-01T00:05:00Z",
                "seed": seed,
                "initial_equity": 1000,
                "fees_bps": 0,
                "slippage_bps": 0,
                **limits,
            },
        )

    assert response.status_code == status
    if detail is not None:
        assert detail in response.json()["detail"]
