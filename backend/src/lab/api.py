"""HTTP process and database health endpoints."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from psycopg import AsyncConnection
from psycopg import Error as PsycopgError

from lab.config import ConfigurationError, database_url
from lab.strategy.definitions import thaw
from lab.strategy.registry import create_default_registry

app = FastAPI(title="Crypto Strategy Lab API")
strategy_registry = create_default_registry()


@app.get("/api/strategies")
async def list_strategies() -> dict[str, object]:
    """Expose registered strategies and their parameter schemas to clients."""
    return {
        "strategies": [
            {
                "id": strategy_id,
                "parameter_schema": thaw(strategy_registry.parameter_schema(strategy_id)),
            }
            for strategy_id in strategy_registry.registered_ids
        ]
    }


@app.get("/healthz", include_in_schema=False)
async def health() -> dict[str, str]:
    """Report that the API process can answer requests."""
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False, response_model=None)
async def readiness() -> dict[str, str] | JSONResponse:
    """Report ready only when PostgreSQL answers a connection and query."""
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            await connection.execute("SELECT 1")
    except (ConfigurationError, PsycopgError, OSError):
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}
