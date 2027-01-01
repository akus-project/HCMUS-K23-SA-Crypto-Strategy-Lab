"""Owner ancestry exercised against disposable PostgreSQL research records."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import jwt
import psycopg
import pytest
from psycopg import AsyncConnection

from lab.api import app
from lab.backtest.engine import Simulation
from lab.backtest.evaluation import Metrics
from lab.backtest.experiments import ENGINE_VERSION, ExperimentInput, ExperimentRepository
from lab.market import Candle
from lab.market.persistence import CandleRepository
from lab.search.orchestration import SearchOrchestrator
from lab.search.queue import PostgresJobQueue
from lab.search.result_events import ResultEventRepository
from lab.strategy import StrategyDefinition, create_default_registry
from lab.strategy.persistence import StrategyDefinitionRepository


@pytest.mark.parametrize(
    "table",
    ("strategy_definitions", "search_runs", "jobs", "experiments", "result_outbox"),
)
def test_private_research_roots_have_nonnullable_owner(table: str) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        row = connection.execute(
            """
            SELECT is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s AND column_name = 'owner_id'
            """,
            (table,),
        ).fetchone()
    assert row == ("NO",)


@pytest.mark.parametrize(
    ("table", "constraint"),
    (
        ("experiments", "fk_experiments_owned_definition"),
        ("jobs", "fk_jobs_owned_run"),
        ("result_outbox", "fk_outbox_owned_run"),
        ("result_outbox", "fk_outbox_owned_experiment"),
    ),
)
def test_private_research_ancestry_is_database_enforced(table: str, constraint: str) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        row = connection.execute(
            """
            SELECT contype FROM pg_constraint
            WHERE conrelid = %s::regclass AND conname = %s
            """,
            (table, constraint),
        ).fetchone()
    assert row == ("f",)


@pytest.mark.asyncio
async def test_job_cannot_cross_owner_ancestry_even_with_valid_run() -> None:
    run_id = uuid4()
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            await PostgresJobQueue(connection).create_run(
                run_id=run_id,
                seed=17,
                inputs={},
                limits={"max_candidates": 1},
                owner_id="oidc:synthetic-owner-a",
            )
            with pytest.raises(psycopg.errors.ForeignKeyViolation):
                await connection.execute(
                    """
                    INSERT INTO jobs
                        (id, run_id, job_class, payload, state, owner_id)
                    VALUES (%s, %s, 'candidate_evaluation', '{}', 'queued', %s)
                    """,
                    (uuid4(), run_id, "oidc:synthetic-owner-b"),
                )
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


@pytest.mark.asyncio
async def test_run_repository_rejects_foreign_strategy_before_acceptance() -> None:
    run_id = uuid4()
    definition = StrategyDefinition(
        uuid4(),
        1,
        "moving_average",
        f"foreign-run-{run_id}",
        "technical",
        {"fast_window": 1, "slow_window": 2},
        {"type": "object"},
    )
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            await StrategyDefinitionRepository(connection, owner_id="oidc:synthetic-owner-b").add(
                definition
            )
            with pytest.raises(ValueError, match="strategy definition not found"):
                await PostgresJobQueue(connection).create_run(
                    run_id=run_id,
                    seed=17,
                    inputs={
                        "strategy_versions": [
                            {"strategy_id": str(definition.strategy_id), "version": 1}
                        ]
                    },
                    limits={"max_candidates": 1},
                    owner_id="oidc:synthetic-owner-a",
                )
            cursor = await connection.execute(
                "SELECT count(*) FROM search_runs WHERE id = %s", (run_id,)
            )
            assert await cursor.fetchone() == (0,)
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


def test_attribution_audit_is_operator_only_and_append_only() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        row = connection.execute(
            """
            SELECT has_table_privilege(current_user, 'research_attribution_audit', 'SELECT'),
                   has_table_privilege(current_user, 'research_attribution_audit', 'INSERT'),
                   has_table_privilege(current_user, 'research_attribution_audit', 'UPDATE')
            """
        ).fetchone()
    assert row == (False, False, False)
    with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"], connect_timeout=2) as connection:
        row = connection.execute(
            """
            SELECT tgname FROM pg_trigger
            WHERE tgrelid = 'research_attribution_audit'::regclass
              AND tgname = 'research_attribution_immutable'
            """
        ).fetchone()
    assert row == ("research_attribution_immutable",)


@pytest.mark.asyncio
async def test_researcher_role_cannot_attribute_legacy_run() -> None:
    from lab.research_attribution import attribute_legacy_run

    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        with pytest.raises(PermissionError, match="operator"):
            await attribute_legacy_run(
                connection,
                run_id=uuid4(),
                owner_id="oidc:synthetic-target",
                actor="synthetic-operator",
                reason="synthetic rehearsal",
            )


def _other_researcher_token(synthetic_identity: tuple[object, dict[str, object]]) -> str:
    key, _ = synthetic_identity
    now = int(datetime.now(UTC).timestamp())
    return jwt.encode(
        {
            "iss": "https://issuer.example.test",
            "sub": "another-synthetic-researcher",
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


@pytest.mark.asyncio
async def test_same_context_definition_list_excludes_foreign_and_legacy(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
    name = f"private definition {uuid4()}"
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            "/api/strategy-definitions",
            json={
                "strategy_type": "moving_average",
                "name": name,
                "parameters": {"fast_window": 1, "slow_window": 2},
            },
        )
        assert created.status_code == 201, created.text
        own = await client.get("/api/strategy-definitions")
        foreign = await client.get(
            "/api/strategy-definitions",
            headers={"Authorization": f"Bearer {_other_researcher_token(synthetic_identity)}"},
        )
    assert name in [item["name"] for item in own.json()["definitions"]]
    assert name not in [item["name"] for item in foreign.json()["definitions"]]


@pytest.mark.asyncio
async def test_two_owners_can_use_identical_definition_name_and_version(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
    body = {
        "strategy_type": "moving_average",
        "name": f"same-private-name-{uuid4()}",
        "parameters": {"fast_window": 1, "slow_window": 2},
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        first = await client.post("/api/strategy-definitions", json=body)
        second = await client.post(
            "/api/strategy-definitions",
            json=body,
            headers={"Authorization": f"Bearer {_other_researcher_token(synthetic_identity)}"},
        )
    assert first.status_code == second.status_code == 201
    assert first.json()["version"] == second.json()["version"] == 1
    assert first.json()["strategy_id"] != second.json()["strategy_id"]


@pytest.mark.asyncio
async def test_operator_cannot_change_definition_inputs_while_attributing() -> None:
    definition = StrategyDefinition(
        uuid4(),
        1,
        "moving_average",
        f"immutable-attribution-{uuid4()}",
        "technical",
        {"fast_window": 1, "slow_window": 2},
        {"type": "object"},
    )
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection).add(definition)
    async with await AsyncConnection.connect(
        os.environ["MIGRATION_DATABASE_URL"], autocommit=True
    ) as operator:
        for assignment in ("version = version + 1", """parameters = '{"fast_window":2}'"""):
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState):
                await operator.execute(
                    "UPDATE strategy_definitions SET owner_id = 'oidc:synthetic-target', "
                    + assignment
                    + " WHERE strategy_id = %s",
                    (definition.strategy_id,),
                )
        row = await (
            await operator.execute(
                "SELECT owner_id, version, parameters FROM strategy_definitions "
                "WHERE strategy_id = %s",
                (definition.strategy_id,),
            )
        ).fetchone()
        assert row == ("legacy:quarantine", 1, {"fast_window": 1, "slow_window": 2})


@pytest.mark.no_auto_auth
@pytest.mark.asyncio
async def test_verified_loopback_demo_retains_legacy_definition_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definition = StrategyDefinition(
        uuid4(),
        1,
        "moving_average",
        f"000-recovery-quarantined-{uuid4()}",
        "technical",
        {"fast_window": 1, "slow_window": 2},
        {"type": "object"},
    )
    start = datetime(2035, 1, 1, tzinfo=UTC) + timedelta(days=definition.strategy_id.int % 1000)
    inputs = ExperimentInput(
        "BTCUSDT",
        "1m",
        start,
        start + timedelta(minutes=4),
        str(definition.strategy_id),
        definition.strategy_id,
        1,
        definition.parameters,
        1000,
        0,
        0,
        17,
        ENGINE_VERSION,
        "synthetic-legacy",
    )
    async with await AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await StrategyDefinitionRepository(connection).add(definition)
        experiment_id = await ExperimentRepository(connection).add(
            inputs,
            Simulation((), (1000.0, 1000.0), 1000.0),
            Metrics(0.1, 10, 0.6, 0.1, 2, 2.0, 1.0),
        )
        run_id = uuid4()
        await PostgresJobQueue(connection).create_run(
            run_id=run_id,
            seed=17,
            inputs={
                "strategy_versions": [{"strategy_id": str(definition.strategy_id), "version": 1}]
            },
            limits={"max_candidates": 1},
        )
    try:
        monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
        monkeypatch.setattr(app.state, "trusted_demo_launcher", True, raising=False)
        readonly_dsn = os.environ["DATABASE_URL"]
        separator = "&" if "?" in readonly_dsn else "?"
        monkeypatch.setenv(
            "DATABASE_URL",
            readonly_dsn + separator + "options=-c%20default_transaction_read_only%3Don",
        )
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            listed = await client.get("/api/strategy-definitions")
            run = await client.get(f"/api/search-runs/{run_id}")
            detail = await client.get(f"/api/experiments/{experiment_id}")
            trades = await client.get(f"/api/experiments/{experiment_id}/trades")
            listed_experiments = await client.get("/api/experiments")
            refused_write = await client.post(
                "/api/strategy-definitions",
                json={
                    "strategy_type": "moving_average",
                    "name": f"readonly-write-{uuid4()}",
                    "parameters": {"fast_window": 1, "slow_window": 2},
                },
            )
        assert listed.status_code == 200
        assert definition.name in [item["name"] for item in listed.json()["definitions"]]
        assert run.status_code == 200
        assert detail.status_code == 200
        assert detail.json()["inputs"]["dataset_hash"] == str(definition.strategy_id)
        assert trades.status_code == 200
        assert trades.json() == []
        assert listed_experiments.status_code == 200
        assert str(experiment_id) in [item["experiment_id"] for item in listed_experiments.json()]
        assert refused_write.status_code == 503
        assert refused_write.json() == {"detail": "strategy service unavailable"}
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))
            connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


@pytest.mark.asyncio
async def test_foreign_and_unknown_definition_version_references_match(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            "/api/strategy-definitions",
            json={
                "strategy_type": "moving_average",
                "name": f"owned definition {uuid4()}",
                "parameters": {"fast_window": 1, "slow_window": 2},
            },
        )
        assert created.status_code == 201, created.text
        foreign_token = _other_researcher_token(synthetic_identity)
        headers = {"Authorization": f"Bearer {foreign_token}"}
        responses = []
        for identifier in (created.json()["strategy_id"], str(uuid4())):
            responses.append(
                await client.post(
                    "/api/strategy-definitions",
                    headers=headers,
                    json={
                        "strategy_id": identifier,
                        "strategy_type": "moving_average",
                        "name": f"new version {uuid4()}",
                        "parameters": {"fast_window": 1, "slow_window": 2},
                    },
                )
            )
    assert [(item.status_code, item.json()) for item in responses] == [
        (404, {"detail": "strategy definition not found"}),
        (404, {"detail": "strategy definition not found"}),
    ]


@pytest.mark.asyncio
async def test_oidc_rank_and_shadow_status_are_owner_scoped() -> None:
    context = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": "2020-01-01T00:00:00+00:00",
        "end": "2020-01-01T00:04:00+00:00",
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        visible = await client.get("/api/leaderboard", params=context)
        shadow = await client.get("/api/leaderboard/shadow", params=context)
    assert visible.status_code == shadow.status_code == 200
    assert visible.json() == []
    assert shadow.json()["source_revision"] == 0
    assert shadow.json()["rows"] == []


@pytest.mark.no_auto_auth
@pytest.mark.asyncio
async def test_verified_loopback_demo_can_still_read_legacy_ranking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.setattr(app.state, "trusted_demo_launcher", True, raising=False)
    context = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": "2040-01-01T00:00:00+00:00",
        "end": "2040-01-01T00:04:00+00:00",
    }
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        visible = await client.get("/api/leaderboard", params=context)
        shadow = await client.get("/api/leaderboard/shadow", params=context)
    assert visible.status_code == 200
    assert visible.json() == []
    assert shadow.status_code == 200
    assert shadow.json()["rows"] == []


@pytest.mark.asyncio
async def test_accepted_search_and_job_keep_owner_and_foreign_ids_are_hidden(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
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
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        for candle in candles:
            repository.upsert(candle)

    run_ids: list[UUID] = []
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            definition = await client.post(
                "/api/strategy-definitions",
                json={
                    "strategy_type": "moving_average",
                    "name": f"search owner {uuid4()}",
                    "parameters": {"fast_window": 1, "slow_window": 2},
                },
            )
            assert definition.status_code == 201, definition.text
            second = await client.post(
                "/api/strategy-definitions",
                json={
                    "strategy_type": "rsi",
                    "name": f"search owner {uuid4()}",
                    "parameters": {"period": 2},
                },
            )
            assert second.status_code == 201, second.text
            body = {
                "strategy_versions": [
                    {"strategy_id": item.json()["strategy_id"], "version": 1}
                    for item in (definition, second)
                ],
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
            accepted = await client.post("/api/search-runs", json=body)
            if accepted.status_code == 202:
                run_ids.append(UUID(accepted.json()["id"]))
            assert accepted.status_code == 202, accepted.text

            other = {"Authorization": f"Bearer {_other_researcher_token(synthetic_identity)}"}
            for suffix in ("", "/pause", "/resume"):
                method = client.post if suffix else client.get
                foreign = await method(
                    f"/api/search-runs/{accepted.json()['id']}{suffix}", headers=other
                )
                unknown = await method(f"/api/search-runs/{uuid4()}{suffix}", headers=other)
                assert (foreign.status_code, foreign.json()) == (
                    unknown.status_code,
                    unknown.json(),
                )
                assert foreign.status_code == 404

            rejected = await client.post("/api/search-runs", headers=other, json=body)
            if rejected.status_code == 202:
                run_ids.append(UUID(rejected.json()["id"]))
            assert rejected.status_code == 404
            assert rejected.json() == {"detail": "strategy definition not found"}

        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            row = connection.execute(
                """
                SELECT r.owner_id, j.owner_id
                FROM search_runs AS r JOIN jobs AS j ON j.run_id = r.id
                WHERE r.id = %s
                """,
                (run_ids[0],),
            ).fetchone()
        assert row is not None and row[0] == row[1]
        assert row[0].startswith("oidc:")
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            for run_id in run_ids:
                connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))
            connection.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time BETWEEN %s AND %s",
                (start, candles[-1].open_time),
            )


@pytest.mark.asyncio
async def test_foreign_experiment_trades_and_traces_are_indistinguishable_from_unknown(
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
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
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        repository = CandleRepository(connection)
        for candle in candles:
            repository.upsert(candle)

    experiment_id: UUID | None = None
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            definition = await client.post(
                "/api/strategy-definitions",
                json={
                    "strategy_type": "moving_average",
                    "name": f"private experiment {uuid4()}",
                    "parameters": {"fast_window": 1, "slow_window": 2},
                },
            )
            assert definition.status_code == 201, definition.text
            body = {
                "strategy_definition_id": definition.json()["strategy_id"],
                "strategy_version": 1,
                "symbol": "BTCUSDT",
                "timeframe": "1m",
                "start": start.isoformat(),
                "end": candles[-1].open_time.isoformat(),
                "initial_equity": 1000,
                "fees_bps": 0,
                "slippage_bps": 0,
            }
            created = await client.post("/api/experiments", json=body)
            assert created.status_code == 200, created.text
            experiment_id = UUID(created.json()["id"])
            own = await client.get(f"/api/experiments/{experiment_id}")
            assert own.status_code == 200
            own_list = await client.get("/api/experiments")
            assert own_list.status_code == 200
            assert str(experiment_id) in [item["experiment_id"] for item in own_list.json()]

            other = {"Authorization": f"Bearer {_other_researcher_token(synthetic_identity)}"}
            foreign_list = await client.get("/api/experiments", headers=other)
            assert foreign_list.status_code == 200
            assert str(experiment_id) not in [item["experiment_id"] for item in foreign_list.json()]
            for suffix in ("", "/trades", "/trace", "/trace/pages/0"):
                foreign = await client.get(
                    f"/api/experiments/{experiment_id}{suffix}", headers=other
                )
                unknown = await client.get(f"/api/experiments/{uuid4()}{suffix}", headers=other)
                assert (foreign.status_code, foreign.json()) == (
                    unknown.status_code,
                    unknown.json(),
                )
                assert foreign.status_code == 404
            reference = await client.post("/api/experiments", json=body, headers=other)
            assert reference.status_code == 404
            assert reference.json() == {"detail": "strategy definition not found"}
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            if experiment_id is not None:
                connection.execute("DELETE FROM trades WHERE experiment_id = %s", (experiment_id,))
                connection.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))
            connection.execute(
                "DELETE FROM candles WHERE symbol = 'BTCUSDT' AND timeframe = '1m' "
                "AND open_time BETWEEN %s AND %s",
                (start, candles[-1].open_time),
            )


@pytest.mark.asyncio
async def test_worker_persists_candidate_and_outbox_under_run_owner() -> None:
    run_id = uuid4()
    owner = "oidc:synthetic-worker-owner"
    start = datetime(2030, 1, 1, tzinfo=UTC) + timedelta(days=run_id.int % 1000)
    end = start + timedelta(minutes=4)
    inputs: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "dataset_hash": str(run_id),
        "initial_equity": 1000,
        "fees_bps": 0,
        "slippage_bps": 0,
        "owner_id": "oidc:forged-job-owner",
    }
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            queue = PostgresJobQueue(connection)
            await queue.create_run(
                run_id=run_id,
                seed=17,
                inputs=inputs,
                limits={"max_candidates": 2},
                owner_id=owner,
            )
            run = await queue.get_run(run_id)
            assert run["owner_id"] == owner
            async with connection.transaction():
                experiment_id = await SearchOrchestrator(
                    connection, create_default_registry()
                )._persist_accepted_candidate(
                    run_id,
                    0,
                    [],
                    run,
                    Simulation((), (1000.0, 1000.0), 1000.0),
                    Metrics(0.1, 10, 0.6, 0.1, 2, 2.0, 1.0),
                )
            row = await (
                await connection.execute(
                    """
                    SELECT d.owner_id, e.owner_id, o.owner_id
                    FROM result_outbox AS o
                    JOIN experiments AS e ON e.id = o.experiment_id
                    JOIN strategy_definitions AS d
                      ON d.strategy_id = e.strategy_definition_id
                     AND d.version = e.strategy_version
                    WHERE o.run_id = %s AND o.experiment_id = %s
                    """,
                    (run_id, experiment_id),
                )
            ).fetchone()
            assert row == (owner, owner, owner)
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute("DELETE FROM result_outbox WHERE run_id = %s", (run_id,))
            connection.execute("DELETE FROM experiments WHERE dataset_hash = %s", (str(run_id),))
            connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


@pytest.mark.asyncio
async def test_mismatched_result_owner_cannot_advance_source_revision() -> None:
    run_id = uuid4()
    start = datetime(2030, 1, 1, tzinfo=UTC) + timedelta(days=run_id.int % 1000)
    context = ("BTCUSDT", "1m", start, start + timedelta(minutes=4))
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            await PostgresJobQueue(connection).create_run(
                run_id=run_id,
                seed=17,
                inputs={},
                limits={"max_candidates": 2},
                owner_id="oidc:synthetic-result-owner",
            )
            with pytest.raises(ValueError, match="result owner ancestry"):
                async with connection.transaction():
                    await ResultEventRepository(connection).commit(run_id, 0, uuid4(), context)
            cursor = await connection.execute(
                "SELECT count(*) FROM result_outbox WHERE run_id = %s", (run_id,)
            )
            assert (await cursor.fetchone())[0] == 0
            cursor = await connection.execute(
                """
                SELECT source_revision FROM context_revisions
                WHERE symbol = %s AND timeframe = %s
                  AND dataset_start = %s AND dataset_end = %s
                """,
                context,
            )
            assert await cursor.fetchone() is None
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


@pytest.mark.asyncio
async def test_operator_claims_complete_legacy_graph_with_immutable_audit() -> None:
    from lab.research_attribution import attribute_legacy_run

    run_id = uuid4()
    owner = "oidc:synthetic-attributed-owner"
    start = datetime(2030, 1, 1, tzinfo=UTC) + timedelta(days=run_id.int % 1000)
    end = start + timedelta(minutes=4)
    definition = StrategyDefinition(
        uuid4(),
        1,
        "moving_average",
        f"legacy-{run_id}",
        "technical",
        {"fast_window": 1, "slow_window": 2},
        {"type": "object"},
    )
    inputs: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "dataset_hash": str(run_id),
        "initial_equity": 1000,
        "fees_bps": 0,
        "slippage_bps": 0,
        "strategy_versions": [{"strategy_id": str(definition.strategy_id), "version": 1}],
    }
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            await StrategyDefinitionRepository(connection).add(definition)
            queue = PostgresJobQueue(connection)
            await queue.create_run(
                run_id=run_id, seed=17, inputs=inputs, limits={"max_candidates": 1}
            )
            await queue.enqueue(run_id, "search_step", {})
            run = await queue.get_run(run_id)
            async with connection.transaction():
                await SearchOrchestrator(
                    connection, create_default_registry()
                )._persist_accepted_candidate(
                    run_id,
                    0,
                    [{"strategy_id": str(definition.strategy_id), "version": 1}],
                    run,
                    Simulation((), (1000.0, 1000.0), 1000.0),
                    Metrics(0.1, 10, 0.6, 0.1, 2, 2.0, 1.0),
                )
            await connection.execute(
                "UPDATE search_runs SET state = 'completed', completed_at = now() WHERE id = %s",
                (run_id,),
            )
            await connection.execute(
                "UPDATE jobs SET state = 'succeeded', completed_at = now() WHERE run_id = %s",
                (run_id,),
            )
            evidence = await (
                await connection.execute(
                    """
                    SELECT e.dataset_hash, e.combination, o.event_id
                    FROM experiments e JOIN result_outbox o ON o.experiment_id = e.id
                    WHERE o.run_id = %s
                    """,
                    (run_id,),
                )
            ).fetchone()
        async with await AsyncConnection.connect(
            os.environ["MIGRATION_DATABASE_URL"], autocommit=True
        ) as operator:
            async with operator.transaction():
                trace_id = uuid4()
                await operator.execute(
                    """
                    INSERT INTO trace_jobs (id, experiment_id, state)
                    SELECT %s, experiment_id, 'queued'
                    FROM result_outbox WHERE run_id = %s LIMIT 1
                    """,
                    (trace_id, run_id),
                )
                with pytest.raises(ValueError, match="active"):
                    await attribute_legacy_run(
                        operator,
                        run_id=run_id,
                        owner_id=owner,
                        actor="synthetic-operator",
                        reason="active trace refusal",
                    )
                await operator.execute("DELETE FROM trace_jobs WHERE id = %s", (trace_id,))
            with pytest.raises(RuntimeError, match="rollback rehearsal"):
                async with operator.transaction():
                    await attribute_legacy_run(
                        operator,
                        run_id=run_id,
                        owner_id=owner,
                        actor="synthetic-operator",
                        reason="rollback rehearsal",
                    )
                    raise RuntimeError("rollback rehearsal")
            before_claim = await (
                await operator.execute("SELECT owner_id FROM search_runs WHERE id = %s", (run_id,))
            ).fetchone()
            assert before_claim == ("legacy:quarantine",)
            audit_count = await (
                await operator.execute(
                    "SELECT count(*) FROM research_attribution_audit WHERE run_id = %s",
                    (run_id,),
                )
            ).fetchone()
            assert audit_count == (0,)
            audit_id = await attribute_legacy_run(
                operator,
                run_id=run_id,
                owner_id=owner,
                actor="synthetic-operator",
                reason="synthetic graph rehearsal",
            )
            row = await (
                await operator.execute(
                    """
                    SELECT r.owner_id, j.owner_id, d.owner_id, e.owner_id,
                           candidate.owner_id, o.owner_id
                    FROM search_runs r JOIN jobs j ON j.run_id = r.id
                    JOIN strategy_definitions d ON d.strategy_id = %s
                    JOIN result_outbox o ON o.run_id = r.id
                    JOIN experiments e ON e.id = o.experiment_id
                    JOIN strategy_definitions candidate
                      ON candidate.strategy_id = e.strategy_definition_id
                    WHERE r.id = %s
                    """,
                    (definition.strategy_id, run_id),
                )
            ).fetchone()
            assert row == (owner,) * 6
            unchanged = await (
                await operator.execute(
                    """
                    SELECT e.dataset_hash, e.combination, o.event_id
                    FROM experiments e JOIN result_outbox o ON o.experiment_id = e.id
                    WHERE o.run_id = %s
                    """,
                    (run_id,),
                )
            ).fetchone()
            assert unchanged == evidence
            audit = await (
                await operator.execute(
                    "SELECT actor, reason, old_owner_id, new_owner_id, evidence "
                    "FROM research_attribution_audit WHERE id = %s",
                    (audit_id,),
                )
            ).fetchone()
            assert audit is not None and audit[:4] == (
                "synthetic-operator",
                "synthetic graph rehearsal",
                "legacy:quarantine",
                owner,
            )
            assert audit[4]["experiment_count"] == 1
            assert audit[4]["before_sha256"] == audit[4]["after_sha256"]
            assert audit[4]["row_counts"]["result_outbox"] == 1
            assert audit[4]["row_counts"]["strategy_definitions"] == 2
            with pytest.raises(ValueError, match="legacy"):
                await attribute_legacy_run(
                    operator,
                    run_id=run_id,
                    owner_id=owner,
                    actor="synthetic-operator",
                    reason="repeat",
                )
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState):
                await operator.execute(
                    "UPDATE research_attribution_audit SET reason = 'rewritten' WHERE id = %s",
                    (audit_id,),
                )
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute("DELETE FROM result_outbox WHERE run_id = %s", (run_id,))
            connection.execute("DELETE FROM jobs WHERE run_id = %s", (run_id,))
            connection.execute("DELETE FROM experiments WHERE dataset_hash = %s", (str(run_id),))
            connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


@pytest.mark.asyncio
@pytest.mark.parametrize("reference_kind", ["job", "definition"])
async def test_operator_refuses_definition_used_by_another_graph(reference_kind: str) -> None:
    from lab.research_attribution import attribute_legacy_run

    source_run_id, other_run_id = uuid4(), uuid4()
    definition = StrategyDefinition(
        uuid4(),
        1,
        "moving_average",
        f"shared-{source_run_id}",
        "technical",
        {"fast_window": 1, "slow_window": 2},
        {"type": "object"},
    )
    reference = {"strategy_id": str(definition.strategy_id), "version": 1}
    try:
        async with await AsyncConnection.connect(
            os.environ["DATABASE_URL"], autocommit=True
        ) as connection:
            await StrategyDefinitionRepository(connection).add(definition)
            queue = PostgresJobQueue(connection)
            await queue.create_run(
                run_id=source_run_id,
                seed=17,
                inputs={"strategy_versions": [reference]},
                limits={"max_candidates": 1},
            )
            await queue.create_run(
                run_id=other_run_id,
                seed=17,
                inputs={},
                limits={"max_candidates": 1},
            )
            if reference_kind == "job":
                await queue.enqueue(
                    other_run_id,
                    "candidate_evaluation",
                    {"members": [reference]},
                    candidate_index=0,
                )
            else:
                await StrategyDefinitionRepository(connection).add(
                    StrategyDefinition(
                        uuid4(),
                        1,
                        "composite",
                        f"shared-composite-{source_run_id}",
                        "search",
                        {"children": [reference], "policy": "majority"},
                        {"type": "object"},
                    )
                )
            await connection.execute(
                "UPDATE search_runs SET state = 'completed', completed_at = now() "
                "WHERE id IN (%s, %s)",
                (source_run_id, other_run_id),
            )
            await connection.execute(
                "UPDATE jobs SET state = 'failed', completed_at = now() WHERE run_id = %s",
                (other_run_id,),
            )
        async with await AsyncConnection.connect(
            os.environ["MIGRATION_DATABASE_URL"], autocommit=True
        ) as operator:
            with pytest.raises(ValueError, match="shared"):
                await attribute_legacy_run(
                    operator,
                    run_id=source_run_id,
                    owner_id="oidc:synthetic-target",
                    actor="synthetic-operator",
                    reason="synthetic ambiguous graph",
                )
            row = await (
                await operator.execute(
                    "SELECT owner_id FROM strategy_definitions WHERE strategy_id = %s",
                    (definition.strategy_id,),
                )
            ).fetchone()
            assert row == ("legacy:quarantine",)
            row = await (
                await operator.execute(
                    "SELECT count(*) FROM research_attribution_audit WHERE run_id = %s",
                    (source_run_id,),
                )
            ).fetchone()
            assert row == (0,)
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute(
                "DELETE FROM search_runs WHERE id IN (%s, %s)",
                (source_run_id, other_run_id),
            )
