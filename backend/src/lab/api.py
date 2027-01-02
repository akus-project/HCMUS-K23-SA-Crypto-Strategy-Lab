"""HTTP process and database health endpoints."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict, fields
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket
from fastapi import Path as ApiPath
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from psycopg import AsyncConnection, connect
from psycopg import Error as PsycopgError
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.requests import HTTPConnection

from lab.backtest.engine import simulate
from lab.backtest.evaluation import evaluate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    ExperimentRepository,
    dataset_hash,
    source_revision,
)
from lab.config import (
    ConfigurationError,
    active_sentiment_model_version,
    database_url,
    identity_mode,
    oidc_settings,
    public_multi_user_requested,
    search_candidate_window,
    sentiment_search_approval,
)
from lab.deployment_policy import evaluate_deployment_policy, normalize_origin
from lab.identity import IdentityRejected, OIDCVerifier
from lab.leaderboard.persistence import LEADERBOARD_UPDATED_CHANNEL, LeaderboardRepository
from lab.leaderboard.ranking import SortMetric
from lab.leaderboard.shadow import ShadowReader
from lab.market.binance import BinanceMarketSource
from lab.market.models import Candle
from lab.market.persistence import CandleRepository
from lab.market.scope import (
    SUPPORTED_SYMBOLS,
    SUPPORTED_TIMEFRAMES,
    TIMEFRAME_MINUTES,
    validate_market_request,
)
from lab.market.service import ingest_market
from lab.metrics import render_classification_metrics, render_queue_metrics
from lab.news.classification import PostgresClassificationJobQueue
from lab.news.persistence import NewsRepository, SentimentRepository
from lab.news.sentiment import (
    SCORE_MAPPING_VERSION,
    SentimentSnapshot,
    build_sentiment_snapshot,
)
from lab.news.strategy import (
    AsOfSentimentSource,
    build_sentiment_provenance,
    register_sentiment_strategy,
    strategy_uses_sentiment,
)
from lab.observability import configure_logging, correlation_context
from lab.platform.market_websocket import MarketHub
from lab.platform.ws_tickets import consume_ticket, extract_protocol_ticket, mint_ticket
from lab.search.admission import (
    AdmissionRepository,
    IdempotencyConflict,
    IdempotencyExpired,
    IdempotencyKeyInvalid,
    QuotaExceeded,
    canonical_request_digest,
    validate_idempotency_key,
)
from lab.search.bounds import SearchLimits
from lab.search.queue import PostgresJobQueue
from lab.search.random import RandomCandidateGenerator
from lab.search.result_events import advance_context
from lab.strategy.definitions import StrategyDefinition, thaw
from lab.strategy.persistence import StrategyDefinitionRepository
from lab.strategy.registry import create_default_registry
from lab.strategy.resolution import StrategyDefinitionResolver
from lab.trace.persistence import PostgresTraceRepository, TraceSlotBusy, TraceStorageFull

configure_logging()
logger = logging.getLogger("lab.api.request")
market_hub = MarketHub()


async def _listen_for_leaderboard_updates() -> None:
    while True:
        try:
            async with await AsyncConnection.connect(
                database_url(), autocommit=True, connect_timeout=2
            ) as connection:
                # Channel name is an internal constant, never supplied by a request.
                await connection.execute(f"LISTEN {LEADERBOARD_UPDATED_CHANNEL}")
                market_hub.resync_leaderboards()
                async for notice in connection.notifies():
                    try:
                        update = json.loads(notice.payload)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(update, dict):
                        market_hub.publish_leaderboard(update)
        except (ConfigurationError, PsycopgError, OSError):
            logger.warning("leaderboard_update_listener_unavailable")
        await asyncio.sleep(2)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if public_multi_user_requested():
        decision = evaluate_deployment_policy(expected_role="api")
        if not decision.public_multi_user_allowed:
            raise ConfigurationError(
                "public multi-user deployment gate denied: " + ", ".join(decision.denied_reasons)
            )
    mode = identity_mode()
    if mode == "trusted-demo" and (
        not getattr(_app.state, "trusted_demo_launcher", False) or os.environ.get("LAB_DEPLOYED")
    ):
        raise ConfigurationError("trusted demo requires a verified loopback launcher")
    settings = oidc_settings() if mode == "oidc" else None
    async with httpx.AsyncClient(timeout=5) as client:
        if settings is not None:
            _app.state.verifier = OIDCVerifier(
                issuer=settings.issuer,
                audience=settings.audience,
                jwks_url=settings.jwks_url,
                required_scope=settings.required_scope,
                client=client,
            )
        feed = asyncio.create_task(
            ingest_market(
                BinanceMarketSource(client), market_hub.publish, market_hub.report_failure
            )
        )
        leaderboard = asyncio.create_task(_listen_for_leaderboard_updates())
        try:
            yield
        finally:
            feed.cancel()
            leaderboard.cancel()
            for task in (feed, leaderboard):
                with suppress(asyncio.CancelledError):
                    await task


app = FastAPI(title="Crypto Strategy Lab API", lifespan=_lifespan)
strategy_registry = create_default_registry()
register_sentiment_strategy(strategy_registry)


def _encrypted_transport(connection: HTTPConnection) -> bool:
    if connection.url.scheme in {"https", "wss"}:
        return True
    forwarded = connection.headers.get("x-forwarded-proto", "")
    return forwarded.split(",")[0].strip().lower() == "https"


def _origin_allowed(connection: HTTPConnection, approved_origins: tuple[str, ...]) -> bool:
    origin = connection.headers.get("origin")
    if origin is None:
        return True
    normalized = normalize_origin(origin)
    return normalized is not None and normalized in approved_origins


def _valid_ws_origin(socket: WebSocket) -> bool:
    origin = socket.headers.get("origin")
    if public_multi_user_requested():
        decision = evaluate_deployment_policy(expected_role="api")
        if not decision.public_multi_user_allowed or not origin:
            return False
        normalized = normalize_origin(origin)
        return normalized is not None and normalized in decision.approved_origins
    if not origin:
        return True
    try:
        from urllib.parse import urlparse

        parsed = urlparse(origin)
        origin_host = parsed.hostname or ""
        request_host = socket.url.hostname or ""
        if not origin_host or not request_host:
            return False
        if origin_host == request_host:
            return True
        return (
            ipaddress.ip_address(origin_host).is_loopback
            and ipaddress.ip_address(request_host).is_loopback
        )
    except ValueError:
        return False


@app.post("/api/ws/ticket")
async def issue_ws_ticket(request: Request) -> dict[str, str]:
    try:
        async with await AsyncConnection.connect(
            database_url(), autocommit=True, connect_timeout=2
        ) as connection:
            ticket, expires_at = await mint_ticket(connection, request.state.principal)
        return {"ticket": ticket, "expires_at": expires_at.isoformat()}
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(
            status_code=503, detail="websocket ticket service unavailable"
        ) from error


@app.websocket("/ws")
async def live_candles(socket: WebSocket) -> None:
    if any(param in socket.query_params for param in ("ticket", "token", "access_token")):
        await socket.close(code=1008, reason="Credentials must not be passed in URL")
        return
    if public_multi_user_requested():
        decision = evaluate_deployment_policy(expected_role="api")
        if not decision.public_multi_user_allowed:
            await socket.close(code=1011, reason="Public deployment gate denied")
            return
        if not _encrypted_transport(socket):
            await socket.close(code=1008, reason="TLS required")
            return
    if not _valid_ws_origin(socket):
        await socket.close(code=1008, reason="Invalid WebSocket origin")
        return

    raw_ticket, subprotocol = extract_protocol_ticket(socket.headers.get("sec-websocket-protocol"))
    try:
        mode = identity_mode()
    except ConfigurationError:
        await socket.close(code=1011, reason="Identity service unavailable")
        return

    owner_id: str | None = None
    if raw_ticket is not None:
        try:
            async with await AsyncConnection.connect(
                database_url(), autocommit=True, connect_timeout=2
            ) as connection:
                owner_id = await consume_ticket(connection, raw_ticket)
        except (ConfigurationError, PsycopgError, OSError):
            await socket.close(code=1011, reason="Ticket verification unavailable")
            return
        if owner_id is None:
            await socket.close(code=4401, reason="Invalid or expired WebSocket ticket")
            return
    elif mode == "trusted-demo" and _trusted_demo_request(socket):
        owner_id = "demo:local-only"
    else:
        await socket.close(code=4401, reason="Authenticated WebSocket ticket required")
        return

    await market_hub.serve(socket, owner_id=owner_id, subprotocol=subprotocol)


class ExperimentRequest(BaseModel):
    symbol: str
    timeframe: str
    start: datetime
    end: datetime
    strategy_definition_id: UUID | None = None
    strategy_version: int | None = Field(default=None, ge=1)
    strategy_type: str | None = None
    parameters: dict[str, object] | None = None
    persist: bool = True
    initial_equity: float = Field(gt=0)
    fees_bps: float = Field(ge=0)
    slippage_bps: float = Field(ge=0, lt=10000)
    seed: int | None = None
    sentiment_window_seconds: int = Field(default=3600, gt=0)


@app.get("/api/news")
async def news(
    coin: Literal["BTCUSDT", "ETHUSDT"] = "BTCUSDT",
    limit: int = Query(default=50, ge=1, le=100),
    window: int = Query(default=3600, gt=0),
) -> dict[str, object]:
    now = datetime.now(UTC)
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            items, total, unclassified, last_crawl = await NewsRepository(connection).read_window(
                coin=coin,
                as_of_time=now,
                window_seconds=window,
                limit=limit,
                model_version=active_sentiment_model_version(),
                score_mapping_version=SCORE_MAPPING_VERSION,
            )
        return {
            "coin": coin,
            "window_seconds": window,
            "as_of_time": now,
            "total_count": total,
            "unclassified_count": unclassified,
            "last_crawl_time": last_crawl,
            "items": [
                dict(asdict(item), sentiment=asdict(result) if result else None)
                for item, result in items
            ],
        }
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="news service unavailable") from error


async def _sentiment_snapshot(coin: str, window: int) -> SentimentSnapshot:
    now = datetime.now(UTC)
    model_version = active_sentiment_model_version()
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            classifications = await SentimentRepository(connection).list_eligible_classifications(
                coin=coin,
                as_of_time=now,
                window_seconds=window,
                model_version=model_version,
                score_mapping_version=SCORE_MAPPING_VERSION,
            )
        return build_sentiment_snapshot(
            coin=coin,
            as_of_time=now,
            window_seconds=window,
            model_version=model_version,
            score_mapping_version=SCORE_MAPPING_VERSION,
            classifications=classifications,
            created_at=now,
        )
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="news service unavailable") from error
    except (ValueError, OverflowError) as error:
        raise HTTPException(status_code=400, detail="invalid sentiment window") from error


@app.get("/api/sentiment")
async def sentiment(
    coin: Literal["BTCUSDT", "ETHUSDT"] = "BTCUSDT",
    window: int = Query(default=3600, gt=0),
) -> dict[str, object]:
    return asdict(await _sentiment_snapshot(coin, window))


@app.get("/api/sentiment/distribution")
async def sentiment_distribution(
    coin: Literal["BTCUSDT", "ETHUSDT"] = "BTCUSDT",
    window: int = Query(default=3600, gt=0),
) -> dict[str, object]:
    snapshot = await _sentiment_snapshot(coin, window)
    return {
        "coin": coin,
        "as_of_time": snapshot.as_of_time,
        "window_seconds": window,
        "model_version": snapshot.model_version,
        "score_mapping_version": snapshot.score_mapping_version,
        "item_count": snapshot.item_count,
        **asdict(snapshot.distribution),
    }


class StrategyVersionRequest(BaseModel):
    strategy_id: UUID
    version: int = Field(ge=1)


class SearchRunRequest(BaseModel):
    strategy_versions: list[StrategyVersionRequest] = Field(min_length=2)
    symbol: str
    timeframe: str
    start: datetime
    end: datetime
    seed: int = Field(ge=-(2**31), lt=2**31)
    initial_equity: float = Field(gt=0)
    fees_bps: float = Field(ge=0)
    slippage_bps: float = Field(ge=0, lt=10000)
    max_candidates: int | None = Field(default=None, ge=1)
    max_duration_seconds: float | None = Field(default=None, gt=0)
    max_no_improvement: int | None = Field(default=None, ge=1)
    sentiment_window_seconds: int = Field(default=3600, gt=0)


def _load_history(symbol: str, timeframe: str, start: datetime, end: datetime) -> list[Candle]:
    with connect(database_url(), connect_timeout=2) as connection:
        return CandleRepository(connection).history(symbol, timeframe, start, end)


def _sentiment_config(
    window_seconds: int,
    *,
    model_version: str | None = None,
    score_mapping_version: str | None = None,
) -> dict[str, object]:
    return {
        "window_seconds": window_seconds,
        "model_version": model_version or active_sentiment_model_version(),
        "score_mapping_version": score_mapping_version or SCORE_MAPPING_VERSION,
    }


async def _load_sentiment_source(
    connection: AsyncConnection,
    *,
    coin: str,
    start: datetime,
    end: datetime,
    config: dict[str, object],
) -> AsOfSentimentSource:
    window_seconds = config["window_seconds"]
    model_version = config["model_version"]
    score_mapping_version = config["score_mapping_version"]
    if type(window_seconds) is not int:
        raise ValueError("sentiment window_seconds must be an integer")
    if not isinstance(model_version, str) or not isinstance(score_mapping_version, str):
        raise ValueError("sentiment versions must be strings")
    records = await SentimentRepository(connection).list_sentiment_records(
        coin=coin,
        start=start,
        end=end,
        window_seconds=window_seconds,
        model_version=model_version,
        score_mapping_version=score_mapping_version,
    )
    return AsOfSentimentSource(
        records=tuple(records),
        coin=coin,
        window_seconds=window_seconds,
        model_version=model_version,
        score_mapping_version=score_mapping_version,
    )


def _decision_times(candles: list[Candle]) -> list[datetime]:
    return [
        candle.open_time + timedelta(minutes=TIMEFRAME_MINUTES[candle.timeframe])
        for candle in candles[:-1]
    ]


async def _definitions_use_sentiment(
    definitions: list[StrategyDefinition],
    repository: StrategyDefinitionRepository,
) -> bool:
    resolver = StrategyDefinitionResolver(repository, strategy_registry)
    for definition in definitions:
        strategy = await resolver.resolve(definition.strategy_id, definition.version)
        if strategy_uses_sentiment(strategy):
            return True
    return False


@app.get("/api/experiments")
async def list_experiments(
    request: Request,
    symbol: str | None = None,
    timeframe: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, object]]:
    """List completed experiments inside the requested date bounds (unranked)."""
    clauses = [
        "status = 'completed'",
        "(owner_id = %s OR (%s = 'demo:local-only' AND owner_id = 'legacy:quarantine'))",
    ]
    params: list[object] = [request.state.principal, request.state.principal]
    if symbol is not None:
        clauses.append("symbol = %s")
        params.append(symbol)
    if timeframe is not None:
        clauses.append("timeframe = %s")
        params.append(timeframe)
    if start is not None:
        clauses.append("dataset_start >= %s")
        params.append(start)
    if end is not None:
        clauses.append("dataset_end <= %s")
        params.append(end)
    params.append(limit)
    where_sql = " AND ".join(clauses)
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            cursor = await connection.execute(
                f"""
                SELECT id, symbol, timeframe, dataset_start, dataset_end,
                       strategy_definition_id, strategy_version, metrics, completed_at
                FROM experiments
                WHERE {where_sql}
                ORDER BY completed_at DESC, id DESC
                LIMIT %s
                """,
                params,
            )
            rows = await cursor.fetchall()
            return [
                {
                    "experiment_id": str(row[0]),
                    "symbol": row[1],
                    "timeframe": row[2],
                    "dataset_start": row[3],
                    "dataset_end": row[4],
                    "strategy_definition_id": str(row[5]),
                    "strategy_version": row[6],
                    "metrics": row[7],
                    "completed_at": row[8],
                }
                for row in rows
            ]
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="experiment service unavailable") from error


@app.post("/api/experiments")
async def create_experiment(request: ExperimentRequest, http_request: Request) -> dict[str, object]:
    try:
        validate_market_request(request.symbol, request.timeframe, request.start, request.end)
        candles = await run_in_threadpool(
            _load_history, request.symbol, request.timeframe, request.start, request.end
        )
        if request.strategy_type is not None and not request.persist:
            strategy = strategy_registry.create(request.strategy_type, request.parameters or {})
            sentiment_config = (
                _sentiment_config(request.sentiment_window_seconds)
                if strategy_uses_sentiment(strategy)
                else None
            )
            sentiment_source = None
            if sentiment_config is not None:
                async with await AsyncConnection.connect(
                    database_url(), connect_timeout=2
                ) as connection:
                    sentiment_source = await _load_sentiment_source(
                        connection,
                        coin=request.symbol,
                        start=request.start,
                        end=request.end,
                        config=sentiment_config,
                    )
            result = simulate(
                candles,
                strategy,
                initial_equity=request.initial_equity,
                fees_bps=request.fees_bps,
                slippage_bps=request.slippage_bps,
                sentiment_source=sentiment_source.resolve if sentiment_source else None,
            )
            metrics = evaluate(result, timeframe=request.timeframe)
            response: dict[str, object] = {
                "id": None,
                "metrics": asdict(metrics),
                "dataset_hash": dataset_hash(candles),
                "trades": [asdict(trade) for trade in result.trades],
            }
            if sentiment_config is not None:
                response["provenance"] = {
                    "sentiment": build_sentiment_provenance(
                        sentiment_config, result.sentiment_inputs
                    )
                }
            return response

        if request.strategy_definition_id is None or request.strategy_version is None:
            raise ValueError("strategy_definition_id and strategy_version are required")

        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            definitions = StrategyDefinitionRepository(
                connection, owner_id=http_request.state.principal
            )
            try:
                definition = await definitions.get(
                    request.strategy_definition_id, request.strategy_version
                )
            except ValueError as error:
                raise HTTPException(
                    status_code=404, detail="strategy definition not found"
                ) from error
            strategy = await StrategyDefinitionResolver(definitions, strategy_registry).resolve(
                request.strategy_definition_id, request.strategy_version
            )
            sentiment_config = (
                _sentiment_config(request.sentiment_window_seconds)
                if strategy_uses_sentiment(strategy)
                else None
            )
            sentiment_source = None
            if sentiment_config is not None:
                sentiment_source = await _load_sentiment_source(
                    connection,
                    coin=request.symbol,
                    start=request.start,
                    end=request.end,
                    config=sentiment_config,
                )
            result = simulate(
                candles,
                strategy,
                initial_equity=request.initial_equity,
                fees_bps=request.fees_bps,
                slippage_bps=request.slippage_bps,
                sentiment_source=sentiment_source.resolve if sentiment_source else None,
            )
            metrics = evaluate(result, timeframe=request.timeframe)
            provenance = (
                {"sentiment": build_sentiment_provenance(sentiment_config, result.sentiment_inputs)}
                if sentiment_config is not None
                else None
            )
            inputs = ExperimentInput(
                request.symbol,
                request.timeframe,
                request.start,
                request.end,
                dataset_hash(candles),
                request.strategy_definition_id,
                request.strategy_version,
                definition.parameters,
                request.initial_equity,
                request.fees_bps,
                request.slippage_bps,
                request.seed,
                ENGINE_VERSION,
                source_revision(),
                provenance=provenance,
            )
            async with connection.transaction():
                experiment_id = await ExperimentRepository(connection).add(
                    inputs, result, metrics, owner_id=http_request.state.principal
                )
                await advance_context(
                    connection,
                    (request.symbol, request.timeframe, request.start, request.end),
                    owner_id=http_request.state.principal,
                )
                await LeaderboardRepository(connection).refresh_context(
                    request.symbol,
                    request.timeframe,
                    request.start,
                    request.end,
                    owner_id=http_request.state.principal,
                )
        return {
            "id": str(experiment_id),
            "metrics": asdict(metrics),
            "dataset_hash": inputs.dataset_hash,
        }
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="experiment service unavailable") from error


async def _leaderboard_owner(
    connection: AsyncConnection,
    principal: str,
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
) -> str:
    if principal != "demo:local-only":
        return principal
    cursor = await connection.execute(
        """
        SELECT EXISTS(
            SELECT 1 FROM leaderboard_entries
            WHERE owner_id = 'demo:local-only'
              AND symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
        ) OR EXISTS(
            SELECT 1 FROM context_revisions
            WHERE owner_id = 'demo:local-only'
              AND symbol = %s AND timeframe = %s AND dataset_start = %s AND dataset_end = %s
        )
        """,
        (symbol, timeframe, start, end, symbol, timeframe, start, end),
    )
    row = await cursor.fetchone()
    return "demo:local-only" if row and row[0] else "legacy:quarantine"


@app.get("/api/leaderboard")
async def leaderboard(
    request: Request,
    response: Response,
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    sort_by: SortMetric = "score",
    descending: bool | None = None,
    limit: int = Query(default=10, ge=1),
) -> list[dict[str, object]]:
    try:
        validate_market_request(symbol, timeframe, start, end)
        context = (symbol, timeframe, start, end)
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            owner_id = await _leaderboard_owner(
                connection, request.state.principal, symbol, timeframe, start, end
            )
            entries = await LeaderboardRepository(connection).entries(
                symbol,
                timeframe,
                start,
                end,
                owner_id=owner_id,
                sort_by=sort_by,
                descending=descending,
                limit=limit,
            )
            source_rev, projected_rev, proj_err, _ = await ShadowReader(connection).status(
                context, owner_id=owner_id
            )
        response.headers["X-Leaderboard-Source-Revision"] = str(source_rev)
        response.headers["X-Leaderboard-Projected-Revision"] = str(projected_rev)
        response.headers["X-Leaderboard-Stale"] = (
            "true" if projected_rev < source_rev or proj_err is not None else "false"
        )
        return [
            {
                "rank": rank,
                "experiment_id": str(entry.experiment_id),
                "symbol": entry.symbol,
                "timeframe": entry.timeframe,
                "dataset_start": entry.dataset_start,
                "dataset_end": entry.dataset_end,
                "dataset_hash": entry.dataset_hash,
                "strategy_definition_id": str(entry.strategy_definition_id),
                "strategy_version": entry.strategy_version,
                "parameters": entry.parameters,
                "completed_at": entry.completed_at,
                "score": entry.score,
                "metrics": asdict(entry.metrics),
            }
            for rank, entry in enumerate(entries, start=1)
        ]
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="leaderboard unavailable") from error


@app.get("/api/leaderboard/shadow")
async def shadow_leaderboard(
    request: Request, symbol: str, timeframe: str, start: datetime, end: datetime
) -> dict[str, object]:
    try:
        validate_market_request(symbol, timeframe, start, end)
        context = (symbol, timeframe, start, end)
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            async with connection.transaction():
                await connection.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                )
                owner_id = await _leaderboard_owner(
                    connection, request.state.principal, symbol, timeframe, start, end
                )
                source, projected, error, rows = await ShadowReader(connection).status(
                    context, owner_id=owner_id
                )
                comparison: dict[str, object] = {"matches_visible": None}
                if projected == source and error is None:
                    visible = await LeaderboardRepository(connection).entries(
                        *context, owner_id=owner_id, limit=1000
                    )
                    comparison["matches_visible"] = [(row[0], row[1], row[2]) for row in rows] == [
                        (entry.experiment_id, rank, entry.score)
                        for rank, entry in enumerate(visible, start=1)
                    ]
        return {
            "source_revision": source,
            "projected_revision": projected,
            "stale": projected < source or error is not None,
            "error": error,
            "rows": [
                {
                    "experiment_id": str(experiment_id),
                    "rank": rank,
                    "score": score,
                    "completed_at": completed_at,
                }
                for experiment_id, rank, score, completed_at in rows[:10]
            ],
            "comparison": comparison,
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="shadow leaderboard unavailable") from error


@app.get("/api/experiments/{experiment_id}")
async def read_experiment(experiment_id: UUID, request: Request) -> dict[str, object]:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            inputs, metrics, _ = await ExperimentRepository(connection).get(
                experiment_id, owner_id=request.state.principal
            )
        input_data = {field.name: getattr(inputs, field.name) for field in fields(inputs)}
        input_data["parameters"] = thaw(inputs.parameters)
        if inputs.provenance is not None:
            input_data["provenance"] = thaw(inputs.provenance)
        return {"id": str(experiment_id), "inputs": input_data, "metrics": asdict(metrics)}
    except ValueError as error:
        raise HTTPException(status_code=404, detail="experiment not found") from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="experiment service unavailable") from error


@app.get("/api/experiments/{experiment_id}/trades")
async def read_experiment_trades(experiment_id: UUID, request: Request) -> list[dict[str, object]]:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            _, _, trades = await ExperimentRepository(connection).get(
                experiment_id, owner_id=request.state.principal
            )
        return [asdict(trade) for trade in trades]
    except ValueError as error:
        raise HTTPException(status_code=404, detail="experiment not found") from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="experiment service unavailable") from error


@app.post("/api/experiments/{experiment_id}/trace", response_model=None)
async def request_experiment_trace(experiment_id: UUID, request: Request) -> JSONResponse:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            status_code, payload = await PostgresTraceRepository(
                connection, owner_id=request.state.principal
            ).request(experiment_id)
        return JSONResponse(status_code=status_code, content=jsonable_encoder(payload))
    except KeyError as error:
        raise HTTPException(status_code=404, detail="experiment not found") from error
    except TraceSlotBusy as error:
        raise HTTPException(status_code=503, detail={"code": "trace_slot_busy"}) from error
    except TraceStorageFull as error:
        raise HTTPException(status_code=503, detail={"code": "trace_storage_full"}) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="trace service unavailable") from error


@app.get("/api/experiments/{experiment_id}/trace")
async def read_experiment_trace(experiment_id: UUID, request: Request) -> JSONResponse:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            payload = await PostgresTraceRepository(
                connection, owner_id=request.state.principal
            ).get_status(experiment_id)
        status_code = 202 if payload["status"] == "pending" else 200
        return JSONResponse(status_code=status_code, content=jsonable_encoder(payload))
    except KeyError as error:
        raise HTTPException(status_code=404, detail="experiment not found") from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="trace service unavailable") from error


@app.get("/api/experiments/{experiment_id}/trace/pages/{page_index}", response_model=None)
async def read_experiment_trace_page(
    experiment_id: UUID, request: Request, page_index: int = ApiPath(ge=0)
) -> JSONResponse:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            status_code, payload = await PostgresTraceRepository(
                connection, owner_id=request.state.principal
            ).get_page(experiment_id, page_index)
        return JSONResponse(status_code=status_code, content=jsonable_encoder(payload))
    except KeyError as error:
        raise HTTPException(status_code=404, detail="experiment not found") from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="trace service unavailable") from error


@app.get("/api/symbols")
def market_scope() -> dict[str, list[str]]:
    return {"symbols": sorted(SUPPORTED_SYMBOLS), "timeframes": sorted(SUPPORTED_TIMEFRAMES)}


@app.get("/api/candles")
async def historical_candles(
    request: Request, symbol: str, timeframe: str, start: datetime, end: datetime
) -> list[dict[str, object]]:
    try:
        validate_market_request(symbol, timeframe, start, end)
        async with await AsyncConnection.connect(
            database_url(), connect_timeout=2, autocommit=True
        ) as connection:
            await AdmissionRepository(connection).enforce_history_rate(request.state.principal)
        candles = await run_in_threadpool(_load_history, symbol, timeframe, start, end)
        return [asdict(candle) for candle in candles]
    except QuotaExceeded as error:
        raise HTTPException(
            status_code=429,
            detail=error.detail,
            headers={"Retry-After": str(error.retry_after)},
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="market data unavailable") from error


@app.post("/api/search-runs", status_code=202)
async def create_search_run(request: SearchRunRequest, http_request: Request) -> dict[str, object]:
    try:
        idempotency_key = validate_idempotency_key(http_request.headers.get("idempotency-key"))
        validate_market_request(request.symbol, request.timeframe, request.start, request.end)
        limits = SearchLimits(
            max_candidates=request.max_candidates,
            max_duration_seconds=request.max_duration_seconds,
            max_no_improvement=request.max_no_improvement,
        )
        history = await run_in_threadpool(
            _load_history, request.symbol, request.timeframe, request.start, request.end
        )
        history_hash = await run_in_threadpool(dataset_hash, history)
        inputs: dict[str, object] = {
            "strategy_versions": [
                {"strategy_id": str(item.strategy_id), "version": item.version}
                for item in request.strategy_versions
            ],
            "symbol": request.symbol,
            "timeframe": request.timeframe,
            "start": request.start.isoformat(),
            "end": request.end.isoformat(),
            "dataset_hash": history_hash,
            "initial_equity": request.initial_equity,
            "fees_bps": request.fees_bps,
            "slippage_bps": request.slippage_bps,
        }
        stored_limits: dict[str, object] = {
            "max_candidates": limits.max_candidates,
            "max_duration_seconds": limits.max_duration_seconds,
            "max_no_improvement": limits.max_no_improvement,
        }
        async with await AsyncConnection.connect(
            database_url(), connect_timeout=2, autocommit=True
        ) as connection:
            repository = StrategyDefinitionRepository(
                connection, owner_id=http_request.state.principal
            )
            try:
                definitions = [
                    await repository.get(item.strategy_id, item.version)
                    for item in request.strategy_versions
                ]
            except ValueError as error:
                raise HTTPException(
                    status_code=404, detail="strategy definition not found"
                ) from error
            RandomCandidateGenerator(definitions, strategy_registry, seed=request.seed)
            if await _definitions_use_sentiment(definitions, repository):
                approval = sentiment_search_approval()
                if not approval.approved:
                    raise ValueError(
                        "sentiment_search_not_approved: optional sentiment search requires "
                        "explicit eligibility approval"
                    )
                if (
                    request.max_candidates is None
                    or request.max_candidates > approval.max_candidates
                ):
                    raise ValueError(
                        "sentiment_search_resource_limit: max_candidates must be within the "
                        f"approved sentiment search budget of {approval.max_candidates}"
                    )
                sentiment_config = _sentiment_config(request.sentiment_window_seconds)
                sentiment_source = await _load_sentiment_source(
                    connection,
                    coin=request.symbol,
                    start=request.start,
                    end=request.end,
                    config=sentiment_config,
                )
                if not any(
                    sentiment_source.resolve(decision_time).available
                    for decision_time in _decision_times(history)
                ):
                    raise ValueError(
                        "sentiment_input_unavailable: no eligible versioned classifications "
                        "for the pinned model and mapping"
                    )
                inputs["sentiment"] = sentiment_config
            request_digest = canonical_request_digest(
                {"seed": request.seed, "inputs": inputs, "limits": stored_limits}
            )
            queue = PostgresJobQueue(connection)
            admission = AdmissionRepository(connection)
            async with connection.transaction():
                if idempotency_key is not None:
                    existing_run_id = await admission.check_or_lock_receipt(
                        http_request.state.principal,
                        "create_search_run",
                        idempotency_key,
                        request_digest,
                    )
                    if existing_run_id is not None:
                        existing = await queue.get_run(
                            existing_run_id, owner_id=http_request.state.principal
                        )
                        return _search_run_response(existing)
                await admission.enforce_search_budgets(http_request.state.principal)
                run_id = uuid4()
                await queue.create_run(
                    run_id=run_id,
                    seed=request.seed,
                    inputs=inputs,
                    limits=stored_limits,
                    parallel_window=search_candidate_window(),
                    owner_id=http_request.state.principal,
                )
                await queue.enqueue(run_id, "search_step", {})
                if idempotency_key is not None:
                    await admission.record_receipt(
                        http_request.state.principal,
                        "create_search_run",
                        idempotency_key,
                        request_digest,
                        run_id,
                    )
                run = await queue.get_run(run_id, owner_id=http_request.state.principal)
        return _search_run_response(run)
    except IdempotencyKeyInvalid as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (IdempotencyConflict, IdempotencyExpired) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except QuotaExceeded as error:
        raise HTTPException(
            status_code=429,
            detail=error.detail,
            headers={"Retry-After": str(error.retry_after)},
        ) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="search service unavailable") from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/search-runs/{run_id}")
async def read_search_run(run_id: UUID, request: Request) -> dict[str, object]:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            run = await PostgresJobQueue(connection).get_run(
                run_id, owner_id=request.state.principal
            )
        return _search_run_response(run)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="search run not found") from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="search service unavailable") from error


@app.post("/api/search-runs/{run_id}/pause")
async def pause_search_run(run_id: UUID, request: Request) -> dict[str, object]:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            queue = PostgresJobQueue(connection)
            await queue.request_pause(run_id, owner_id=request.state.principal)
            run = await queue.get_run(run_id, owner_id=request.state.principal)
        return _search_run_response(run)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="search run not found") from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="search service unavailable") from error


@app.post("/api/search-runs/{run_id}/resume")
async def resume_search_run(run_id: UUID, request: Request) -> dict[str, object]:
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            queue = PostgresJobQueue(connection)
            await queue.resume(run_id, owner_id=request.state.principal)
            run = await queue.get_run(run_id, owner_id=request.state.principal)
        return _search_run_response(run)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="search run not found") from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="search service unavailable") from error


def _search_run_response(run: dict[str, object]) -> dict[str, object]:
    return {
        "id": str(run["id"]),
        "state": run["state"],
        "tested": run["tested"],
        "current_candidate": run["current_candidate_index"],
        "failure_count": run["failure_count"],
        "reserved": run["reserved"],
        "evaluated": run["evaluated"],
        "accepted": run["accepted"],
        "discarded": run["discarded"],
        "failed": run["failed"],
        "best_score": run["best_score"],
        "stop_reason": run["stop_reason"],
        "created_at": run["created_at"],
        "started_at": run["started_at"],
        "completed_at": run["completed_at"],
    }


class StrategyDefinitionCreateRequest(BaseModel):
    strategy_type: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=64)
    parameters: dict[str, Any] = Field(default_factory=dict)
    strategy_id: UUID | None = None


def _serialize_definition(definition: StrategyDefinition) -> dict[str, object]:
    return {
        "strategy_id": str(definition.strategy_id),
        "version": definition.version,
        "strategy_type": definition.strategy_type,
        "name": definition.name,
        "category": definition.category,
        "parameters": thaw(definition.parameters),
        "params_schema": thaw(definition.params_schema),
    }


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


@app.get("/api/strategy-definitions")
async def list_strategy_definitions(
    request: Request,
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, object]:
    """List persisted immutable strategy definition versions."""
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            definitions = await StrategyDefinitionRepository(connection).list_all(
                owner_id=request.state.principal, limit=limit
            )
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="strategy service unavailable") from error
    return {"definitions": [_serialize_definition(definition) for definition in definitions]}


@app.post("/api/strategy-definitions", status_code=201)
async def create_strategy_definition(
    request: StrategyDefinitionCreateRequest,
    http_request: Request,
) -> dict[str, object]:
    """Validate against the startup registry and persist a versioned strategy definition."""
    if request.strategy_type not in strategy_registry.registered_ids:
        raise HTTPException(
            status_code=400, detail=f"unknown strategy type: {request.strategy_type}"
        )
    params_schema = strategy_registry.parameter_schema(request.strategy_type)
    category = (
        request.category.strip()
        if request.category is not None
        else ("sentiment" if request.strategy_type == "sentiment" else "technical")
    )
    try:
        strategy_registry.create(request.strategy_type, request.parameters)
    except (KeyError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    try:
        async with await AsyncConnection.connect(
            database_url(), connect_timeout=2, autocommit=True
        ) as connection:
            repository = StrategyDefinitionRepository(connection)
            strategy_id = request.strategy_id or uuid4()
            async with connection.transaction():
                version = (
                    await repository.next_version(
                        strategy_id, owner_id=http_request.state.principal
                    )
                    if request.strategy_id is not None
                    else 1
                )
                definition = StrategyDefinition(
                    strategy_id=strategy_id,
                    version=version,
                    strategy_type=request.strategy_type,
                    name=request.name.strip(),
                    category=category,
                    parameters=request.parameters,
                    params_schema=params_schema,
                )
                await repository.add(definition, owner_id=http_request.state.principal)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="strategy definition not found") from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except UniqueViolation as error:
        raise HTTPException(
            status_code=409, detail="strategy definition version already exists"
        ) from error
    except (ConfigurationError, PsycopgError, OSError) as error:
        raise HTTPException(status_code=503, detail="strategy service unavailable") from error
    return _serialize_definition(definition)


_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _trusted_demo_request(request: HTTPConnection) -> bool:
    if not getattr(request.app.state, "trusted_demo_launcher", False):
        return False
    if os.environ.get("LAB_DEPLOYED") or request.headers.get("authorization"):
        return False
    if any(
        name in request.headers
        for name in (
            "forwarded",
            "x-forwarded-for",
            "x-forwarded-host",
            "x-forwarded-proto",
            "x-real-ip",
            "x-original-host",
        )
    ):
        return False
    try:
        server = request.scope["server"]
        client = request.scope["client"]
        return (
            ipaddress.ip_address(server[0]).is_loopback
            and ipaddress.ip_address(client[0]).is_loopback
            and ipaddress.ip_address(request.url.hostname or "").is_loopback
        )
    except (KeyError, TypeError, ValueError, IndexError):
        return False


@app.middleware("http")
async def request_logging(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Add a safe request correlation ID and emit a query-free completion log."""
    supplied_id = request.headers.get("x-request-id", "")
    request_id = supplied_id if _REQUEST_ID_PATTERN.fullmatch(supplied_id) else str(uuid4())
    started = time.perf_counter()
    with correlation_context(request_id=request_id):
        try:
            response: Response
            public_denied: Response | None = None
            if public_multi_user_requested() and request.url.path not in {
                "/healthz",
                "/readyz",
            }:
                decision = evaluate_deployment_policy(expected_role="api")
                if not decision.public_multi_user_allowed:
                    public_denied = JSONResponse(
                        status_code=503,
                        content={"detail": "public multi-user deployment gate denied"},
                    )
                elif not _encrypted_transport(request):
                    public_denied = JSONResponse(
                        status_code=403, content={"detail": "TLS required"}
                    )
                elif not _origin_allowed(request, decision.approved_origins):
                    public_denied = JSONResponse(
                        status_code=403, content={"detail": "origin not approved"}
                    )
            if public_denied is not None:
                response = public_denied
            elif request.url.path.startswith("/api/"):
                try:
                    mode = identity_mode()
                    if mode == "oidc":
                        oidc_settings()
                except ConfigurationError:
                    response = JSONResponse(
                        status_code=503, content={"detail": "identity service unavailable"}
                    )
                else:
                    if mode == "trusted-demo" and _trusted_demo_request(request):
                        request.state.principal = "demo:local-only"
                        response = await call_next(request)
                    elif mode == "trusted-demo":
                        response = JSONResponse(
                            status_code=503, content={"detail": "identity service unavailable"}
                        )
                    else:
                        authorization = request.headers.getlist("authorization")
                        if (
                            len(authorization) != 1
                            or not authorization[0].startswith("Bearer ")
                            or authorization[0].count(" ") != 1
                        ):
                            response = JSONResponse(
                                status_code=401, content={"detail": "invalid access token"}
                            )
                        else:
                            verifier: OIDCVerifier | None = getattr(
                                request.app.state, "verifier", None
                            )
                            if verifier is None:
                                response = JSONResponse(
                                    status_code=503,
                                    content={"detail": "identity service unavailable"},
                                )
                            else:
                                try:
                                    request.state.principal = await verifier.verify(
                                        authorization[0].removeprefix("Bearer ")
                                    )
                                except IdentityRejected:
                                    response = JSONResponse(
                                        status_code=401, content={"detail": "invalid access token"}
                                    )
                                else:
                                    response = await call_next(request)
            else:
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
    if (
        public_multi_user_requested()
        and not evaluate_deployment_policy(expected_role="api").public_multi_user_allowed
    ):
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            await connection.execute("SELECT 1")
    except (ConfigurationError, PsycopgError, OSError):
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False, response_model=None)
async def metrics() -> Response:
    """Expose measured durable-queue state without substituting zeros on database errors."""
    try:
        async with await AsyncConnection.connect(database_url(), connect_timeout=2) as connection:
            snapshot = await PostgresJobQueue(connection).metrics()
            classification_backlog = await PostgresClassificationJobQueue(connection).backlog(
                model_version=active_sentiment_model_version(),
                score_mapping_version=SCORE_MAPPING_VERSION,
            )
    except (ConfigurationError, PsycopgError, OSError):
        return Response(
            content="queue metrics unavailable\n",
            status_code=503,
            media_type="text/plain; version=0.0.4",
        )
    return Response(
        content=render_queue_metrics(snapshot)
        + render_classification_metrics(classification_backlog),
        media_type="text/plain; version=0.0.4",
    )
