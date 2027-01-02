from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import httpx
import psycopg
from test_worker_process_health import worker_process as worker_process

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_CONFIG = PROJECT_ROOT / "migrations" / "alembic.ini"


def test_postgres_answers_select_one() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        assert connection.execute("SELECT 1").fetchone() == (1,)


def test_migrations_are_idempotent_and_create_only_declared_tables() -> None:
    command = ["alembic", "-c", str(ALEMBIC_CONFIG), "upgrade", "head"]
    migration_environment = os.environ | {"DATABASE_URL": os.environ["MIGRATION_DATABASE_URL"]}
    subprocess.run(command, check=True, capture_output=True, text=True, env=migration_environment)
    subprocess.run(command, check=True, capture_output=True, text=True, env=migration_environment)

    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        tables = connection.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
        ).fetchall()
        applied_revisions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        is_superuser = connection.execute(
            "SELECT rolsuper FROM pg_roles WHERE rolname = current_user"
        ).fetchone()[0]
        can_create_public_objects = connection.execute(
            "SELECT has_schema_privilege(current_user, 'public', 'CREATE')"
        ).fetchone()[0]
        table_owner = connection.execute(
            "SELECT tableowner FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename = 'strategy_definitions'"
        ).fetchone()[0]
        trace_grants = connection.execute(
            """
            SELECT
                has_table_privilege(current_user, 'trace_jobs', 'SELECT'),
                has_table_privilege(current_user, 'trace_jobs', 'INSERT'),
                has_table_privilege(current_user, 'trace_jobs', 'UPDATE'),
                has_table_privilege(current_user, 'trace_artifacts', 'SELECT'),
                has_table_privilege(current_user, 'trace_artifacts', 'INSERT'),
                has_table_privilege(current_user, 'trace_artifacts', 'UPDATE'),
                has_table_privilege(current_user, 'trace_staging_pages', 'DELETE'),
                has_table_privilege(current_user, 'trace_storage_budget', 'UPDATE'),
                has_table_privilege(current_user, 'queue_dispatch_state', 'UPDATE')
            """
        ).fetchone()
        news_grants = connection.execute(
            "SELECT has_table_privilege(current_user, 'news_items', 'SELECT'), "
            "has_table_privilege(current_user, 'news_items', 'INSERT'), "
            "has_table_privilege(current_user, 'news_items', 'UPDATE'), "
            "has_table_privilege(current_user, 'news_items', 'DELETE')"
        ).fetchone()
        sentiment_grants = connection.execute(
            "SELECT has_table_privilege(current_user, 'sentiment_results', 'SELECT'), "
            "has_table_privilege(current_user, 'sentiment_results', 'INSERT'), "
            "has_table_privilege(current_user, 'sentiment_results', 'UPDATE'), "
            "has_table_privilege(current_user, 'sentiment_snapshots', 'SELECT'), "
            "has_table_privilege(current_user, 'sentiment_snapshots', 'INSERT'), "
            "has_table_privilege(current_user, 'sentiment_snapshots', 'UPDATE')"
        ).fetchone()
        outbox_grants = connection.execute(
            "SELECT has_table_privilege(current_user, 'context_revisions', 'UPDATE'), "
            "has_table_privilege(current_user, 'result_outbox', 'INSERT'), "
            "has_table_privilege(current_user, 'result_outbox', 'UPDATE'), "
            "has_table_privilege(current_user, 'shadow_leaderboard_entries', 'DELETE')"
        ).fetchone()
        classification_grants = connection.execute(
            "SELECT has_table_privilege(current_user, 'classification_jobs', 'SELECT'), "
            "has_table_privilege(current_user, 'classification_jobs', 'INSERT'), "
            "has_table_privilege(current_user, 'classification_jobs', 'UPDATE'), "
            "has_table_privilege(current_user, 'classification_jobs', 'DELETE')"
        ).fetchone()

    assert {table[0] for table in tables} == {
        "strategy_definitions",
        "candles",
        "experiments",
        "trades",
        "leaderboard_entries",
        "search_runs",
        "jobs",
        "queue_dispatch_state",
        "trace_jobs",
        "trace_artifacts",
        "trace_candle_pages",
        "trace_point_pages",
        "trace_staging_pages",
        "trace_storage_budget",
        "news_items",
        "sentiment_results",
        "sentiment_snapshots",
        "context_revisions",
        "result_outbox",
        "shadow_leaderboard_entries",
        "research_attribution_audit",
        "ws_tickets",
        "admission_receipts",
        "admission_rate_events",
        "owner_dispatch_state",
        "result_outbox_quarantine",
        "classification_jobs",
    }
    assert applied_revisions == [("0018_streams_result_projection",)]
    assert is_superuser is False
    assert can_create_public_objects is False
    assert table_owner == "lab_migrator"
    assert trace_grants == (True, True, True, True, True, False, True, True, True)
    assert news_grants == (True, True, False, False)
    assert sentiment_grants == (True, True, False, True, True, False)
    assert outbox_grants == (True, True, True, True)
    assert classification_grants == (True, True, True, False)


def test_populated_ownership_downgrade_preserves_lineage_and_payloads() -> None:
    from uuid import uuid4

    run_id = uuid4()
    with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
        connection.execute(
            "INSERT INTO search_runs (id, state, seed, inputs, limits) "
            "VALUES (%s, 'completed', 17, '{}', '{}')",
            (run_id,),
        )
    try:
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            before = connection.execute(
                "SELECT to_jsonb(r) FROM search_runs r WHERE id = %s", (run_id,)
            ).fetchone()
        result = subprocess.run(
            ["alembic", "-c", str(ALEMBIC_CONFIG), "downgrade", "0012_result_outbox_shadow"],
            capture_output=True,
            text=True,
            env=os.environ | {"DATABASE_URL": os.environ["MIGRATION_DATABASE_URL"]},
            timeout=30,
            check=False,
        )
        assert result.returncode != 0
        assert (
            "cannot discard research owner lineage; use read-only rollback" in result.stderr
            or "cannot discard multi-owner ranking state during downgrade" in result.stderr
            or "cannot discard durable admission receipts during downgrade" in result.stderr
            or "cannot discard projector cutover or quarantine state during downgrade"
            in result.stderr
        )
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            after = connection.execute(
                "SELECT to_jsonb(r) FROM search_runs r WHERE id = %s", (run_id,)
            ).fetchone()
            revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        assert before == after
        assert revision == ("0018_streams_result_projection",)
    finally:
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"]) as connection:
            connection.execute("DELETE FROM search_runs WHERE id = %s", (run_id,))


def test_api_service_reports_liveness_and_database_readiness() -> None:
    base_url = os.environ["API_BASE_URL"]
    health = httpx.get(f"{base_url}/healthz", timeout=3)
    readiness = httpx.get(f"{base_url}/readyz", timeout=3)
    metrics = httpx.get(f"{base_url}/metrics", timeout=3)

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert readiness.status_code == 200
    assert readiness.json() == {"status": "ready"}
    assert metrics.status_code == 200
    assert metrics.headers["content-type"].startswith("text/plain; version=0.0.4")
    assert "# HELP csl_queue_jobs" in metrics.text
    assert 'job_class="candidate_evaluation",state="queued"' in metrics.text
    assert "run_id" not in metrics.text
    assert "job_id" not in metrics.text


def test_web_service_serves_the_offline_dashboard() -> None:
    base_url = os.environ["WEB_BASE_URL"]
    response = httpx.get(base_url, timeout=3)

    assert response.status_code == 200
    assert "<title>Crypto Strategy Lab</title>" in response.text
    script_path = re.search(r'src="([^"]+\.js)"', response.text)
    assert script_path is not None
    script = httpx.get(f"{base_url}{script_path.group(1)}", timeout=3)
    assert script.status_code == 200
    assert script.headers["content-type"].split(";", 1)[0] == "text/javascript"
    assert "Feed disconnected" in script.text
    assert "No market data" in script.text


def test_running_worker_reports_readiness_with_database(
    worker_process: subprocess.Popen[str],
) -> None:
    assert worker_process.poll() is None
    result = subprocess.run(
        [sys.executable, "-m", "lab.worker", "--check"],
        check=False,
        capture_output=True,
        text=True,
        env=os.environ.copy(),
        timeout=5,
    )

    assert result.returncode == 0, result.stderr
