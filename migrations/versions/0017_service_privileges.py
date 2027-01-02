"""Replace shared runtime grants with isolated workload roles."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017_service_privileges"
down_revision = "0016_classification_jobs"
branch_labels = None
depends_on = None

LEGACY_ROLE = "lab_app"
WORKLOAD_ROLES = ("lab_api", "lab_search", "lab_projector", "lab_model")
FIXTURE_ROLE = "lab_fixture"

WORKLOAD_TABLE_PRIVILEGES = {
    "lab_api": {
        "strategy_definitions": "SELECT, INSERT",
        "candles": "SELECT, INSERT, UPDATE",
        "experiments": "SELECT, INSERT",
        "trades": "SELECT, INSERT",
        "leaderboard_entries": "SELECT, INSERT, DELETE",
        "search_runs": "SELECT, INSERT, UPDATE",
        "jobs": "SELECT, INSERT, UPDATE",
        "queue_dispatch_state": "SELECT, UPDATE",
        "admission_receipts": "SELECT, INSERT",
        "admission_rate_events": "SELECT, INSERT, DELETE",
        "ws_tickets": "SELECT, INSERT, UPDATE",
        "context_revisions": "SELECT, INSERT, UPDATE",
        "shadow_leaderboard_entries": "SELECT",
        "news_items": "SELECT",
        "sentiment_results": "SELECT",
        "trace_jobs": "SELECT, INSERT, UPDATE",
        "trace_artifacts": "SELECT",
        "trace_candle_pages": "SELECT",
        "trace_point_pages": "SELECT",
        "trace_storage_budget": "SELECT, UPDATE",
        "classification_jobs": "SELECT",
    },
    "lab_search": {
        "strategy_definitions": "SELECT, INSERT",
        "candles": "SELECT",
        "experiments": "SELECT, INSERT",
        "trades": "SELECT, INSERT",
        "leaderboard_entries": "SELECT, INSERT, DELETE",
        "search_runs": "SELECT, INSERT, UPDATE",
        "jobs": "SELECT, INSERT, UPDATE",
        "queue_dispatch_state": "SELECT, UPDATE",
        "owner_dispatch_state": "SELECT, INSERT, UPDATE",
        "context_revisions": "SELECT, INSERT, UPDATE",
        "result_outbox": "SELECT, INSERT",
        "news_items": "SELECT, INSERT",
        "sentiment_results": "SELECT",
        "trace_jobs": "SELECT, INSERT, UPDATE",
        "trace_artifacts": "SELECT, INSERT",
        "trace_candle_pages": "SELECT, INSERT",
        "trace_point_pages": "SELECT, INSERT",
        "trace_staging_pages": "SELECT, INSERT, UPDATE, DELETE",
        "trace_storage_budget": "SELECT, UPDATE",
    },
    "lab_projector": {
        "context_revisions": "SELECT, UPDATE",
        "result_outbox": "SELECT",
        "experiments": "SELECT",
        "shadow_leaderboard_entries": "SELECT, INSERT, DELETE",
    },
    "lab_model": {
        "classification_jobs": "SELECT, INSERT, UPDATE",
        "news_items": "SELECT, INSERT",
        "sentiment_results": "SELECT, INSERT",
        "sentiment_snapshots": "SELECT, INSERT",
    },
}

LEGACY_TABLE_PRIVILEGES = {
    "alembic_version": "SELECT",
    "strategy_definitions": "SELECT, INSERT",
    "candles": "SELECT, INSERT, UPDATE",
    "experiments": "SELECT, INSERT",
    "trades": "SELECT, INSERT",
    "leaderboard_entries": "SELECT, INSERT, DELETE",
    "search_runs": "SELECT, INSERT, UPDATE",
    "jobs": "SELECT, INSERT, UPDATE",
    "queue_dispatch_state": "SELECT, UPDATE",
    "trace_jobs": "SELECT, INSERT, UPDATE",
    "trace_artifacts": "SELECT, INSERT",
    "trace_candle_pages": "SELECT, INSERT",
    "trace_point_pages": "SELECT, INSERT",
    "trace_staging_pages": "SELECT, INSERT, UPDATE, DELETE",
    "trace_storage_budget": "SELECT, UPDATE",
    "news_items": "SELECT, INSERT",
    "sentiment_results": "SELECT, INSERT",
    "sentiment_snapshots": "SELECT, INSERT",
    "context_revisions": "SELECT, INSERT, UPDATE",
    "result_outbox": "SELECT, INSERT",
    "shadow_leaderboard_entries": "SELECT, INSERT, DELETE",
    "ws_tickets": "SELECT, INSERT, UPDATE, DELETE",
    "admission_receipts": "SELECT, INSERT, UPDATE",
    "admission_rate_events": "SELECT, INSERT, DELETE",
    "owner_dispatch_state": "SELECT, INSERT, UPDATE",
    "classification_jobs": "SELECT, INSERT, UPDATE",
}


def _role_exists(role: str) -> bool:
    connection = op.get_bind()
    return bool(
        connection.execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}
        ).scalar()
    )


def _fixture_privileges() -> dict[str, str]:
    privileges: dict[str, set[str]] = {"alembic_version": {"SELECT"}}
    for tables in WORKLOAD_TABLE_PRIVILEGES.values():
        for table, granted in tables.items():
            privileges.setdefault(table, set()).update(
                part.strip() for part in granted.split(",")
            )
    return {table: ", ".join(sorted(parts)) for table, parts in sorted(privileges.items())}


def _grant_tables(role: str, tables: dict[str, str]) -> None:
    for table, privileges in tables.items():
        op.execute(f"GRANT {privileges} ON TABLE {table} TO {role}")


def _revoke_all_roles(roles: tuple[str, ...]) -> None:
    joined = ", ".join(roles)
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {joined}")
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {joined}")
    op.execute(f"REVOKE ALL PRIVILEGES ON SCHEMA public FROM {joined}")


def upgrade() -> None:
    roles = list(WORKLOAD_ROLES)
    if _role_exists(FIXTURE_ROLE):
        roles.append(FIXTURE_ROLE)
    _revoke_all_roles(tuple(roles))
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {LEGACY_ROLE}, PUBLIC")
    op.execute(f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {LEGACY_ROLE}, PUBLIC")
    op.execute(f"REVOKE ALL PRIVILEGES ON SCHEMA public FROM {LEGACY_ROLE}, PUBLIC")

    op.execute(f"GRANT USAGE ON SCHEMA public TO {', '.join(WORKLOAD_ROLES)}")
    for role, tables in WORKLOAD_TABLE_PRIVILEGES.items():
        _grant_tables(role, tables)
    op.execute(
        "GRANT USAGE, SELECT ON SEQUENCE admission_rate_events_id_seq TO lab_api"
    )
    if _role_exists(FIXTURE_ROLE):
        op.execute(f"GRANT USAGE ON SCHEMA public TO {FIXTURE_ROLE}")
        _grant_tables(FIXTURE_ROLE, _fixture_privileges())
        op.execute(
            "GRANT USAGE, SELECT ON SEQUENCE admission_rate_events_id_seq TO lab_fixture"
        )


def downgrade() -> None:
    roles = list(WORKLOAD_ROLES)
    if _role_exists(FIXTURE_ROLE):
        roles.append(FIXTURE_ROLE)
    _revoke_all_roles(tuple(roles))
    op.execute(f"GRANT USAGE ON SCHEMA public TO {LEGACY_ROLE}")
    _grant_tables(LEGACY_ROLE, LEGACY_TABLE_PRIVILEGES)
    op.execute(
        "GRANT USAGE, SELECT ON SEQUENCE admission_rate_events_id_seq TO lab_app"
    )
