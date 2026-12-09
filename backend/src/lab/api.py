"""HTTP process and database health endpoints."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict
from datetime import datetime
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from psycopg import AsyncConnection, connect
from psycopg import Error as PsycopgError
from starlette.middleware.base import RequestResponseEndpoint

from lab.config import ConfigurationError, database_url
from lab.market.persistence import CandleRepository
from lab.market.scope import SUPPORTED_SYMBOLS, SUPPORTED_TIMEFRAMES, validate_market_request
from lab.observability import configure_logging, correlation_context
from lab.strategy.definitions import thaw
from lab.strategy.registry import create_default_registry

configure_logging()
logger = logging.getLogger("lab.api.request")
app = FastAPI(title="Crypto Strategy Lab API")
strategy_registry = create_default_registry()


@app.get("/api/symbols")
def market_scope() -> dict[str, list[str]]:
    return {"symbols": sorted(SUPPORTED_SYMBOLS), "timeframes": sorted(SUPPORTED_TIMEFRAMES)}


@app.get("/api/candles")
def historical_candles(
    symbol: str, timeframe: str, start: datetime, end: datetime
) -> list[dict[str, object]]:
    try:
        validate_market_request(symbol, timeframe, start, end)
        with connect(database_url(), connect_timeout=2) as connection:
            candles = CandleRepository(connection).history(symbol, timeframe, start, end)
        return [asdict(candle) for candle in candles]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="market data unavailable") from error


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


_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@app.middleware("http")
async def request_logging(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Add a safe request correlation ID and emit a query-free completion log."""
    supplied_id = request.headers.get("x-request-id", "")
    request_id = supplied_id if _REQUEST_ID_PATTERN.fullmatch(supplied_id) else str(uuid4())
    started = time.perf_counter()
    with correlation_context(request_id=request_id):
        try:
            response = await call_next(request)
        except Exception:
            route = request.scope.get("route")
            logger.exception(
                "request_complete",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": route.path if isinstance(route, APIRoute) else "unmatched",
                    "status_code": 500,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            raise
        response.headers["X-Request-ID"] = request_id
        route = request.scope.get("route")
        logger.info(
            "request_complete",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": route.path if isinstance(route, APIRoute) else "unmatched",
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return response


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
