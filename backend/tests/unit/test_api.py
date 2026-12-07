import httpx
import pytest

from lab.api import app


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
    }
    assert [strategy["id"] for strategy in strategies] == list(expected_parameters)
    for strategy in strategies:
        schema = strategy["parameter_schema"]
        assert schema["type"] == "object"
        assert set(schema["properties"]) == expected_parameters[strategy["id"]]
