"""Cross-cutting negative release-gate trials for authenticated research."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import jwt
import psycopg
import pytest
import websockets
from psycopg import AsyncConnection
from websockets.exceptions import ConnectionClosed, InvalidStatus

from lab.api import app
from lab.backtest.engine import Simulation
from lab.backtest.evaluation import Metrics
from lab.backtest.experiments import ExperimentInput, ExperimentRepository
from lab.leaderboard.persistence import LeaderboardRepository
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.platform.ws_tickets import hash_ticket
from lab.search.admission import MAX_ACTIVE_RUNS_PER_OWNER
from lab.strategy import StrategyDefinition
from lab.strategy.persistence import StrategyDefinitionRepository


def _researcher_token(synthetic_identity: tuple[object, dict[str, object]], subject: str) -> str:
    key, _ = synthetic_identity
    now = int(datetime.now(UTC).timestamp())
    return jwt.encode(
        {
            "iss": "https://issuer.example.test",
            "sub": subject,
            "aud": "research-api",
            "scope": "research:access",
            "iat": now,
            "nbf": now,
            "exp": now + 300,
        },
        key,
        algorithm="RS256",
        headers={"kid": "synthetic-test", "typ": "at+jwt"},
    )


def _principal(subject: str) -> str:
    digest = hashlib.sha256(f"https://issuer.example.test\x00{subject}".encode()).hexdigest()
    return f"oidc:{digest}"


def _websocket_url() -> str:
    base = os.environ["API_BASE_URL"].rstrip("/")
    return base.replace("http://", "ws://").replace("https://", "wss://") + "/ws"


async def _rejected_websocket(uri: str, **kwargs: object) -> None:
    with pytest.raises((InvalidStatus, ConnectionClosed)) as error:
        async with websockets.connect(uri, **kwargs) as socket:
            await socket.recv()
    if isinstance(error.value, InvalidStatus):
        assert error.value.response.status_code == 403
    else:
        assert error.value.rcvd is not None
        assert error.value.rcvd.code in {1008, 4401}


@pytest.mark.asyncio
async def test_websocket_handshake_denies_query_origin_replay_expiry_and_foreign_owner() -> None:
    ws_url = _websocket_url()
    await _rejected_websocket(f"{ws_url}?ticket=leaked-ticket")
    await _rejected_websocket(ws_url, origin="https://attacker.example.test")
    await _rejected_websocket(ws_url)
    await _rejected_websocket(ws_url, subprotocols=["ticket.synthetic-unknown-ticket"])
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url=os.environ["API_BASE_URL"].rstrip("/"), timeout=5
    ) as api:
        issued = await api.post("/api/ws/ticket")
    assert issued.status_code == 200, issued.text
    ticket = issued.json()["ticket"]
    subprotocols = [f"ticket.{ticket}", "lab-v1"]
    async with websockets.connect(ws_url, subprotocols=subprotocols) as socket:
        assert socket.subprotocol == "lab-v1"
        await socket.send(
            json.dumps(
                {
                    "action": "subscribe",
                    "topic": "leaderboard",
                    "symbol": "BTCUSDT",
                    "timeframe": "5m",
                    "start": "2026-01-01T00:00:00+00:00",
                    "end": "2026-01-02T00:00:00+00:00",
                    "owner_id": "oidc:foreign-owner",
                }
            )
        )
        denied = json.loads(await socket.recv())
        assert denied["type"] == "error"
        assert denied["code"] == "forbidden"
    await _rejected_websocket(ws_url, subprotocols=subprotocols)
    async with httpx.AsyncClient(
        transport=transport, base_url=os.environ["API_BASE_URL"].rstrip("/"), timeout=5
    ) as api:
        expiring = await api.post("/api/ws/ticket")
    assert expiring.status_code == 200, expiring.text
    expired_ticket = expiring.json()["ticket"]
    async with await AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        await connection.execute(
            "UPDATE ws_tickets SET expires_at = now() - interval '1 second' WHERE ticket_hash = %s",
            (hash_ticket(expired_ticket),),
        )
    await _rejected_websocket(ws_url, subprotocols=[f"ticket.{expired_ticket}", "lab-v1"])


@pytest.mark.asyncio
async def test_websocket_reconnect_requires_a_fresh_ticket_after_disconnect() -> None:
    ws_url = _websocket_url()
    transport = httpx.ASGITransport(app=app)
    base_url = os.environ["API_BASE_URL"].rstrip("/")
    async with httpx.AsyncClient(transport=transport, base_url=base_url, timeout=5) as api:
        first = await api.post("/api/ws/ticket")
    assert first.status_code == 200, first.text
    first_protocols = [f"ticket.{first.json()['ticket']}", "lab-v1"]
    async with websockets.connect(ws_url, subprotocols=first_protocols) as socket:
        assert socket.subprotocol == "lab-v1"
    await _rejected_websocket(ws_url, subprotocols=first_protocols)
    async with httpx.AsyncClient(transport=transport, base_url=base_url, timeout=5) as api:
        second = await api.post("/api/ws/ticket")
    assert second.status_code == 200, second.text
    second_protocols = [f"ticket.{second.json()['ticket']}", "lab-v1"]
    async with websockets.connect(ws_url, subprotocols=second_protocols) as socket:
        assert socket.subprotocol == "lab-v1"


@pytest.mark.asyncio
async def test_search_idempotency_receipt_denies_duplicate_work_conflict_and_expiry(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
    subject = f"idempotency-owner-{uuid4()}"
    token = _researcher_token(synthetic_identity, subject)
    owner = _principal(subject)
    headers = {"Authorization": f"Bearer {token}"}
    start = datetime(2035, 1, 1, tzinfo=UTC) + timedelta(days=uuid4().int % 1000)
    candles = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(100 + index),
            Decimal(101 + index),
            Decimal(99 + index),
            Decimal(100 + index),
            None,
            True,
        )
        for index in range(5)
    ]
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        for candle in candles:
            repository.upsert(candle)

    key = f"idempotency-{uuid4()}"
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            definitions = []
            for strategy_type, parameters in (
                ("moving_average", {"fast_window": 1, "slow_window": 2}),
                ("rsi", {"period": 2}),
            ):
                created = await client.post(
                    "/api/strategy-definitions",
                    headers=headers,
                    json={
                        "strategy_type": strategy_type,
                        "name": f"idempotent {uuid4()}",
                        "parameters": parameters,
                    },
                )
                assert created.status_code == 201, created.text
                definitions.append(
                    {
                        "strategy_id": created.json()["strategy_id"],
                        "version": created.json()["version"],
                    }
                )
            body = {
                "strategy_versions": definitions,
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": candles[-1].open_time.isoformat(),
                "seed": 17,
                "initial_equity": 1000,
                "fees_bps": 0,
                "slippage_bps": 0,
                "max_candidates": 2,
            }
            request_headers = {**headers, "Idempotency-Key": key}
            first, second = await asyncio.gather(
                client.post("/api/search-runs", headers=request_headers, json=body),
                client.post("/api/search-runs", headers=request_headers, json=body),
            )
            assert first.status_code == second.status_code == 202
            assert first.json() == second.json()
            run_id = first.json()["id"]
            retried = await client.post("/api/search-runs", headers=request_headers, json=body)
            assert retried.status_code == 202
            assert retried.json()["id"] == run_id

            conflict = await client.post(
                "/api/search-runs",
                headers=request_headers,
                json={**body, "seed": 18},
            )
            assert conflict.status_code == 409
            assert conflict.json() == {"detail": "idempotency_key_conflict"}

            with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
                admin.execute(
                    "UPDATE admission_receipts SET expires_at = now() - interval '1 second' "
                    "WHERE owner_id = %s AND command = 'create_search_run' "
                    "AND idempotency_key = %s",
                    (owner, key),
                )
            expired = await client.post("/api/search-runs", headers=request_headers, json=body)
            assert expired.status_code == 409
            assert expired.json() == {"detail": "idempotency_key_expired"}

        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            row = connection.execute(
                """
                SELECT r.id, r.owner_id, count(j.id), min(j.owner_id), max(j.owner_id)
                FROM search_runs AS r JOIN jobs AS j ON j.run_id = r.id
                WHERE r.owner_id = %s
                GROUP BY r.id, r.owner_id
                """,
                (owner,),
            ).fetchone()
        assert row is not None
        assert (str(row[0]), row[1], row[2], row[3], row[4]) == (
            run_id,
            owner,
            1,
            owner,
            owner,
        )
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
            admin.execute(
                "DELETE FROM admission_receipts WHERE owner_id = %s",
                (owner,),
            )
            admin.execute("DELETE FROM admission_rate_events WHERE owner_id = %s", (owner,))
            admin.execute("DELETE FROM search_runs WHERE owner_id = %s", (owner,))
            admin.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time BETWEEN %s AND %s",
                (start, candles[-1].open_time),
            )


@pytest.mark.asyncio
async def test_noisy_owner_quota_returns_429_without_blocking_another_owner(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
    subject_a = f"quota-owner-a-{uuid4()}"
    subject_b = f"quota-owner-b-{uuid4()}"
    owner_a = _principal(subject_a)
    owner_b = _principal(subject_b)
    headers_a = {"Authorization": f"Bearer {_researcher_token(synthetic_identity, subject_a)}"}
    headers_b = {"Authorization": f"Bearer {_researcher_token(synthetic_identity, subject_b)}"}
    start = datetime(2020, 1, 1, tzinfo=UTC) + timedelta(days=uuid4().int % 1000)
    candles = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(100 + index),
            Decimal(101 + index),
            Decimal(99 + index),
            Decimal(100 + index),
            None,
            True,
        )
        for index in range(5)
    ]
    with psycopg.connect(os.environ["DATABASE_URL"]) as candles_connection:
        repository = CandleRepository(candles_connection)
        for candle in candles:
            repository.upsert(candle)

    async def create_definitions(
        client: httpx.AsyncClient, headers: dict[str, str]
    ) -> list[dict[str, object]]:
        definitions = []
        for strategy_type, parameters in (
            ("moving_average", {"fast_window": 1, "slow_window": 2}),
            ("rsi", {"period": 2}),
        ):
            created = await client.post(
                "/api/strategy-definitions",
                headers=headers,
                json={
                    "strategy_type": strategy_type,
                    "name": f"quota {uuid4()}",
                    "parameters": parameters,
                },
            )
            assert created.status_code == 201, created.text
            definitions.append(
                {
                    "strategy_id": created.json()["strategy_id"],
                    "version": created.json()["version"],
                }
            )
        return definitions

    run_ids: list[str] = []
    try:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
            admin.execute(
                "UPDATE search_runs SET state = 'completed' "
                "WHERE state IN ('queued', 'running', 'paused')"
            )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            definitions_a = await create_definitions(client, headers_a)
            definitions_b = await create_definitions(client, headers_b)
            base_body = {
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": candles[-1].open_time.isoformat(),
                "seed": 17,
                "initial_equity": 1000,
                "fees_bps": 0,
                "slippage_bps": 0,
                "max_candidates": 2,
            }
            body_a = {**base_body, "strategy_versions": definitions_a}
            body_b = {**base_body, "strategy_versions": definitions_b}
            for _ in range(MAX_ACTIVE_RUNS_PER_OWNER):
                accepted = await client.post("/api/search-runs", headers=headers_a, json=body_a)
                assert accepted.status_code == 202, accepted.text
                run_ids.append(accepted.json()["id"])
            throttled = await client.post("/api/search-runs", headers=headers_a, json=body_a)
            assert throttled.status_code == 429
            assert throttled.json() == {"detail": "owner active search run quota exceeded"}
            assert int(throttled.headers["retry-after"]) >= 1
            other_owner = await client.post("/api/search-runs", headers=headers_b, json=body_b)
            assert other_owner.status_code == 202, other_owner.text
            run_ids.append(other_owner.json()["id"])
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
            row = admin.execute(
                "SELECT count(*) FROM search_runs WHERE id = ANY(%s)",
                ([UUID(run_id) for run_id in run_ids],),
            ).fetchone()
        assert row == (MAX_ACTIVE_RUNS_PER_OWNER + 1,)
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
            admin.execute(
                "DELETE FROM result_outbox WHERE run_id IN "
                "(SELECT id FROM search_runs WHERE owner_id = ANY(%s))",
                ([owner_a, owner_b],),
            )
            admin.execute(
                "DELETE FROM admission_receipts WHERE owner_id = ANY(%s)",
                ([owner_a, owner_b],),
            )
            admin.execute(
                "DELETE FROM admission_rate_events WHERE owner_id = ANY(%s)",
                ([owner_a, owner_b],),
            )
            admin.execute(
                "DELETE FROM search_runs WHERE owner_id = ANY(%s)",
                ([owner_a, owner_b],),
            )
            admin.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time BETWEEN %s AND %s",
                (start, candles[-1].open_time),
            )


@pytest.mark.asyncio
async def test_oidc_researcher_cannot_list_open_or_rank_legacy_quarantine_graph(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
    subject = f"legacy-matrix-{uuid4()}"
    token = _researcher_token(synthetic_identity, subject)
    headers = {"Authorization": f"Bearer {token}"}
    start = datetime(2020, 1, 1, tzinfo=UTC) + timedelta(days=uuid4().int % 1000)
    end = start + timedelta(minutes=4)
    candles = [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(100 + index),
            Decimal(101 + index),
            Decimal(99 + index),
            Decimal(100 + index),
            None,
            True,
        )
        for index in range(5)
    ]
    with psycopg.connect(os.environ["DATABASE_URL"]) as candles_connection:
        repository = CandleRepository(candles_connection)
        for candle in candles:
            repository.upsert(candle)
    definition = StrategyDefinition(
        uuid4(),
        1,
        "moving_average",
        f"legacy-matrix-{uuid4()}",
        "technical",
        {"fast_window": 1, "slow_window": 2},
        {"type": "object"},
    )
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        end,
        str(definition.strategy_id),
        definition.strategy_id,
        1,
        definition.parameters,
        1000,
        0,
        0,
        17,
        "1",
        "synthetic-legacy",
    )
    experiment_id = None
    try:
        async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
            await StrategyDefinitionRepository(connection).add(definition)
            experiment_id = await ExperimentRepository(connection).add(
                inputs,
                Simulation((), (1000.0, 1000.0), 1000.0),
                Metrics(0.1, 10, 0.6, 0.1, 2, 2.0, 1.0),
            )
            await LeaderboardRepository(connection).refresh_context("BTCUSDT", "1m", start, end)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            definitions = await client.get("/api/strategy-definitions", headers=headers)
            experiments = await client.get("/api/experiments", headers=headers)
            detail = await client.get(f"/api/experiments/{experiment_id}", headers=headers)
            trades = await client.get(f"/api/experiments/{experiment_id}/trades", headers=headers)
            context = {
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": end.isoformat(),
            }
            visible = await client.get("/api/leaderboard", headers=headers, params=context)
            shadow = await client.get("/api/leaderboard/shadow", headers=headers, params=context)
            referenced = await client.post(
                "/api/experiments",
                headers=headers,
                json={
                    "strategy_definition_id": str(definition.strategy_id),
                    "strategy_version": 1,
                    "symbol": "BTCUSDT",
                    "timeframe": "1m",
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "initial_equity": 1000,
                    "fees_bps": 0,
                    "slippage_bps": 0,
                },
            )

        assert definitions.status_code == experiments.status_code == 200
        assert str(definition.strategy_id) not in [
            item["strategy_id"] for item in definitions.json()["definitions"]
        ]
        assert str(experiment_id) not in [item["experiment_id"] for item in experiments.json()]
        assert (detail.status_code, detail.json()) == (404, {"detail": "experiment not found"})
        assert (trades.status_code, trades.json()) == (404, {"detail": "experiment not found"})
        assert visible.status_code == 200 and visible.json() == []
        assert shadow.status_code == 200
        assert shadow.json()["source_revision"] == 0
        assert shadow.json()["rows"] == []
        assert (referenced.status_code, referenced.json()) == (
            404,
            {"detail": "strategy definition not found"},
        )
    finally:
        if experiment_id is not None:
            with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
                admin.execute(
                    "DELETE FROM leaderboard_entries WHERE experiment_id = %s",
                    (experiment_id,),
                )
                admin.execute(
                    "DELETE FROM trades WHERE experiment_id = %s",
                    (experiment_id,),
                )
                admin.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as admin:
            admin.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time BETWEEN %s AND %s",
                (start, candles[-1].open_time),
            )
