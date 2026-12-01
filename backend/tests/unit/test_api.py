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
    assert [strategy["id"] for strategy in strategies] == [
        "moving_average",
        "rsi",
        "bollinger_bands",
        "support_resistance",
    ]
    moving_average = strategies[0]["parameter_schema"]
    assert moving_average["type"] == "object"
    assert moving_average["properties"]["fast_window"] == {
        "type": "integer",
        "minimum": 1,
    }
