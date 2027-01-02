"""Disposable PostgreSQL trials for workload roles, rotation and restore."""

from __future__ import annotations

import os
import secrets
import subprocess
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.errors import InsufficientPrivilege, OperationalError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_CONFIG = PROJECT_ROOT / "migrations" / "alembic.ini"

TABLE_PRIVILEGES = {
    "lab_api": {
        "strategy_definitions": {"SELECT", "INSERT"},
        "candles": {"SELECT", "INSERT", "UPDATE"},
        "experiments": {"SELECT", "INSERT"},
        "trades": {"SELECT", "INSERT"},
        "leaderboard_entries": {"SELECT", "INSERT", "DELETE"},
        "search_runs": {"SELECT", "INSERT", "UPDATE"},
        "jobs": {"SELECT", "INSERT", "UPDATE"},
        "queue_dispatch_state": {"SELECT", "UPDATE"},
        "admission_receipts": {"SELECT", "INSERT"},
        "admission_rate_events": {"SELECT", "INSERT", "DELETE"},
        "ws_tickets": {"SELECT", "INSERT", "UPDATE"},
        "context_revisions": {"SELECT", "INSERT", "UPDATE"},
        "shadow_leaderboard_entries": {"SELECT"},
        "news_items": {"SELECT"},
        "sentiment_results": {"SELECT"},
        "trace_jobs": {"SELECT", "INSERT", "UPDATE"},
        "trace_artifacts": {"SELECT"},
        "trace_candle_pages": {"SELECT"},
        "trace_point_pages": {"SELECT"},
        "trace_storage_budget": {"SELECT", "UPDATE"},
        "classification_jobs": {"SELECT"},
    },
    "lab_search": {
        "strategy_definitions": {"SELECT", "INSERT"},
        "candles": {"SELECT"},
        "experiments": {"SELECT", "INSERT"},
        "trades": {"SELECT", "INSERT"},
        "leaderboard_entries": {"SELECT", "INSERT", "DELETE"},
        "search_runs": {"SELECT", "INSERT", "UPDATE"},
        "jobs": {"SELECT", "INSERT", "UPDATE"},
        "queue_dispatch_state": {"SELECT", "UPDATE"},
        "owner_dispatch_state": {"SELECT", "INSERT", "UPDATE"},
        "context_revisions": {"SELECT", "INSERT", "UPDATE"},
        "result_outbox": {"SELECT", "INSERT", "UPDATE"},
        "result_outbox_quarantine": {"SELECT", "INSERT", "UPDATE"},
        "news_items": {"SELECT", "INSERT"},
        "sentiment_results": {"SELECT"},
        "trace_jobs": {"SELECT", "INSERT", "UPDATE"},
        "trace_artifacts": {"SELECT", "INSERT"},
        "trace_candle_pages": {"SELECT", "INSERT"},
        "trace_point_pages": {"SELECT", "INSERT"},
        "trace_staging_pages": {"SELECT", "INSERT", "UPDATE", "DELETE"},
        "trace_storage_budget": {"SELECT", "UPDATE"},
    },
    "lab_projector": {
        "context_revisions": {"SELECT", "UPDATE"},
        "result_outbox": {"SELECT", "UPDATE"},
        "result_outbox_quarantine": {"SELECT", "INSERT", "UPDATE"},
        "experiments": {"SELECT"},
        "leaderboard_entries": {"SELECT", "INSERT", "DELETE"},
        "shadow_leaderboard_entries": {"SELECT", "INSERT", "DELETE"},
    },
    "lab_model": {
        "classification_jobs": {"SELECT", "INSERT", "UPDATE"},
        "news_items": {"SELECT", "INSERT"},
        "sentiment_results": {"SELECT", "INSERT"},
        "sentiment_snapshots": {"SELECT", "INSERT"},
    },
}
ALL_TABLE_PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
ROLE_ENV = {
    "lab_api": "API_DATABASE_URL",
    "lab_search": "SEARCH_DATABASE_URL",
    "lab_projector": "PROJECTOR_DATABASE_URL",
    "lab_model": "MODEL_DATABASE_URL",
}


def _role_url(role: str) -> str:
    return os.environ[ROLE_ENV[role]]


def _replace_database(url: str, database: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{database}", parts.query, parts.fragment))


def _replace_password(url: str, password: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = f":{parts.port}" if parts.port is not None else ""
    netloc = f"{parts.username}:{password}@{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _fixture_privileges() -> dict[str, set[str]]:
    return {
        "alembic_version": {"SELECT"},
        "strategy_definitions": {"SELECT", "INSERT"},
        "candles": {"SELECT", "INSERT", "UPDATE"},
        "experiments": {"SELECT", "INSERT"},
        "trades": {"SELECT", "INSERT"},
        "leaderboard_entries": {"SELECT", "INSERT", "DELETE"},
        "search_runs": {"SELECT", "INSERT", "UPDATE"},
        "jobs": {"SELECT", "INSERT", "UPDATE"},
        "queue_dispatch_state": {"SELECT", "UPDATE"},
        "trace_jobs": {"SELECT", "INSERT", "UPDATE"},
        "trace_artifacts": {"SELECT", "INSERT"},
        "trace_candle_pages": {"SELECT", "INSERT"},
        "trace_point_pages": {"SELECT", "INSERT"},
        "trace_staging_pages": {"SELECT", "INSERT", "UPDATE", "DELETE"},
        "trace_storage_budget": {"SELECT", "UPDATE"},
        "news_items": {"SELECT", "INSERT"},
        "sentiment_results": {"SELECT", "INSERT"},
        "sentiment_snapshots": {"SELECT", "INSERT"},
        "context_revisions": {"SELECT", "INSERT", "UPDATE"},
        "result_outbox": {"SELECT", "INSERT", "UPDATE"},
        "result_outbox_quarantine": {"SELECT", "INSERT", "UPDATE"},
        "shadow_leaderboard_entries": {"SELECT", "INSERT", "DELETE"},
        "ws_tickets": {"SELECT", "INSERT", "UPDATE", "DELETE"},
        "admission_receipts": {"SELECT", "INSERT", "UPDATE"},
        "admission_rate_events": {"SELECT", "INSERT", "DELETE"},
        "owner_dispatch_state": {"SELECT", "INSERT", "UPDATE"},
        "classification_jobs": {"SELECT", "INSERT", "UPDATE"},
    }


def _expect_denied(connection: psycopg.Connection[object], statement: str) -> None:
    with pytest.raises(InsufficientPrivilege):
        connection.execute(statement)
    connection.rollback()


def _assert_role_matrix(url: str) -> None:
    parts = urlsplit(url)
    role = parts.username
    assert role is not None
    expected = _fixture_privileges() if role == "lab_fixture" else TABLE_PRIVILEGES.get(role, {})
    with psycopg.connect(url, connect_timeout=2) as connection:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version' "
                "UNION ALL SELECT 'alembic_version'"
            ).fetchall()
        ]
        assert connection.execute(
            "SELECT rolsuper FROM pg_roles WHERE rolname = current_user"
        ).fetchone() == (False,)
        assert connection.execute(
            "SELECT has_schema_privilege(current_user, 'public', 'CREATE')"
        ).fetchone() == (False,)
        for table in sorted(tables):
            for privilege in ALL_TABLE_PRIVILEGES:
                allowed = connection.execute(
                    "SELECT has_table_privilege(current_user, %s, %s)",
                    (table, privilege),
                ).fetchone()
                assert allowed == (privilege in expected.get(table, set()),), (
                    role,
                    table,
                    privilege,
                    allowed,
                )


def test_workload_roles_deny_cross_role_access_and_allow_legitimate_reads() -> None:
    with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"], connect_timeout=2) as connection:
        lab_app_can_login = connection.execute(
            "SELECT rolcanlogin FROM pg_roles WHERE rolname = 'lab_app'"
        ).fetchone()
        assert lab_app_can_login == (False,)
        assert connection.execute(
            "SELECT has_table_privilege('lab_app', 'strategy_definitions', 'SELECT')"
        ).fetchone() == (False,)
        assert connection.execute(
            "SELECT has_schema_privilege('lab_app', 'public', 'USAGE')"
        ).fetchone() == (False,)

    for role in ROLE_ENV:
        _assert_role_matrix(_role_url(role))
    _assert_role_matrix(os.environ["DATABASE_URL"])

    with psycopg.connect(_role_url("lab_projector"), connect_timeout=2) as connection:
        assert connection.execute("SELECT count(*) FROM context_revisions").fetchone()
        assert connection.execute("SELECT count(*) FROM result_outbox").fetchone()
        assert connection.execute("SELECT count(*) FROM experiments").fetchone()
        _expect_denied(connection, "SELECT count(*) FROM strategy_definitions")
        _expect_denied(connection, "SELECT count(*) FROM news_items")
        _expect_denied(connection, "CREATE TABLE public.projector_probe (id integer)")

    with psycopg.connect(_role_url("lab_model"), connect_timeout=2) as connection:
        assert connection.execute("SELECT count(*) FROM news_items").fetchone()
        assert connection.execute("SELECT count(*) FROM classification_jobs").fetchone()
        _expect_denied(connection, "SELECT count(*) FROM experiments")
        _expect_denied(connection, "SELECT count(*) FROM search_runs")
        _expect_denied(connection, "DELETE FROM classification_jobs")

    with psycopg.connect(_role_url("lab_search"), connect_timeout=2) as connection:
        assert connection.execute("SELECT count(*) FROM jobs").fetchone()
        assert connection.execute("SELECT count(*) FROM trace_jobs").fetchone()
        _expect_denied(connection, "SELECT count(*) FROM admission_receipts")
        _expect_denied(connection, "SELECT count(*) FROM classification_jobs")
        _expect_denied(connection, "UPDATE strategy_definitions SET owner_id = owner_id")

    with psycopg.connect(_role_url("lab_api"), connect_timeout=2) as connection:
        assert connection.execute("SELECT count(*) FROM strategy_definitions").fetchone()
        assert connection.execute("SELECT count(*) FROM news_items").fetchone()
        assert connection.execute("SELECT count(*) FROM classification_jobs").fetchone()
        _expect_denied(connection, "UPDATE strategy_definitions SET owner_id = owner_id")
        _expect_denied(connection, "SELECT count(*) FROM research_attribution_audit")
        _expect_denied(connection, "CREATE TABLE public.api_probe (id integer)")


def _run_alembic(database_url: str, *arguments: str) -> None:
    result = subprocess.run(
        ["alembic", "-c", str(ALEMBIC_CONFIG), *arguments],
        capture_output=True,
        text=True,
        env=os.environ | {"DATABASE_URL": database_url},
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_service_privileges_roll_back_and_restore_on_disposable_database() -> None:
    admin_url = os.environ["ADMIN_DATABASE_URL"]
    name = f"csl_isolation_{uuid4().hex[:12]}"
    with psycopg.connect(admin_url, autocommit=True, connect_timeout=2) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        database_admin_url = _replace_database(admin_url, name)
        with psycopg.connect(database_admin_url, autocommit=True) as admin_database:
            admin_database.execute(
                sql.SQL("ALTER SCHEMA public OWNER TO {}").format(sql.Identifier("lab_migrator"))
            )
            admin_database.execute(
                sql.SQL(
                    "GRANT CONNECT ON DATABASE {} TO "
                    "lab_migrator, lab_api, lab_search, lab_projector, lab_model, lab_fixture"
                ).format(sql.Identifier(name))
            )
            admin_database.execute(
                sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC, lab_app").format(
                    sql.Identifier(name)
                )
            )

        migrator_url = _replace_database(os.environ["MIGRATION_DATABASE_URL"], name)
        _run_alembic(migrator_url, "upgrade", "head")
        with psycopg.connect(migrator_url) as connection:
            assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
                "0018_streams_result_projection",
            )
            assert connection.execute(
                "SELECT has_table_privilege('lab_app', 'strategy_definitions', 'SELECT')"
            ).fetchone() == (False,)
        with psycopg.connect(_replace_database(_role_url("lab_projector"), name)) as connection:
            assert connection.execute("SELECT count(*) FROM context_revisions").fetchone()
            connection.rollback()
            _expect_denied(connection, "SELECT count(*) FROM strategy_definitions")

        _run_alembic(migrator_url, "downgrade", "0016_classification_jobs")
        with psycopg.connect(migrator_url) as connection:
            assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
                "0016_classification_jobs",
            )
            assert connection.execute(
                "SELECT has_table_privilege('lab_app', 'strategy_definitions', 'SELECT')"
            ).fetchone() == (True,)
            assert connection.execute(
                "SELECT has_table_privilege('lab_projector', 'context_revisions', 'SELECT')"
            ).fetchone() == (False,)

        _run_alembic(migrator_url, "upgrade", "head")
        with psycopg.connect(migrator_url) as connection:
            assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
                "0018_streams_result_projection",
            )
            assert connection.execute(
                "SELECT has_table_privilege('lab_app', 'strategy_definitions', 'SELECT')"
            ).fetchone() == (False,)
            assert connection.execute(
                "SELECT has_table_privilege('lab_projector', 'context_revisions', 'SELECT')"
            ).fetchone() == (True,)
            assert connection.execute(
                "SELECT has_table_privilege('lab_projector', 'strategy_definitions', 'SELECT')"
            ).fetchone() == (False,)
    finally:
        with psycopg.connect(admin_url, autocommit=True, connect_timeout=2) as admin:
            admin.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (name,),
            )
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))


def test_revoked_workload_credential_fails_after_rotation_without_affecting_other_roles() -> None:
    projector_url = _role_url("lab_projector")
    api_url = _role_url("lab_api")
    parts = urlsplit(projector_url)
    role = parts.username
    old_password = parts.password
    assert role == "lab_projector" and old_password
    new_password = secrets.token_hex(24)

    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True) as admin:
        try:
            with psycopg.connect(projector_url, connect_timeout=2) as connection:
                assert connection.execute("SELECT 1").fetchone() == (1,)
            with psycopg.connect(api_url, connect_timeout=2) as connection:
                assert connection.execute("SELECT 1").fetchone() == (1,)

            admin.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(new_password)
                )
            )
            with pytest.raises(OperationalError):
                psycopg.connect(projector_url, connect_timeout=2)

            rotated_url = _replace_password(projector_url, new_password)
            with psycopg.connect(rotated_url, connect_timeout=2) as connection:
                assert connection.execute("SELECT count(*) FROM context_revisions").fetchone()
                connection.rollback()
                _expect_denied(connection, "SELECT count(*) FROM strategy_definitions")
            with psycopg.connect(api_url, connect_timeout=2) as connection:
                assert connection.execute("SELECT 1").fetchone() == (1,)
        finally:
            admin.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(old_password)
                )
            )
    with psycopg.connect(projector_url, connect_timeout=2) as connection:
        assert connection.execute("SELECT 1").fetchone() == (1,)
