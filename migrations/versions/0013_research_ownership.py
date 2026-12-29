"""Quarantine historical research and constrain owner ancestry."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013_research_ownership"
down_revision = "0012_result_outbox_shadow"
branch_labels = None
depends_on = None

LEGACY = "legacy:quarantine"
ROOTS = (
    "strategy_definitions",
    "search_runs",
    "jobs",
    "experiments",
    "result_outbox",
)


def upgrade() -> None:
    # A constant default backfills existing rows without invoking the strategy
    # definition immutability trigger. Omitted future owners stay quarantined.
    for table in ROOTS:
        op.add_column(
            table,
            sa.Column("owner_id", sa.String(128), nullable=False, server_default=LEGACY),
        )

    connection = op.get_bind()
    for sql in (
        "SELECT count(*) FROM jobs j LEFT JOIN search_runs r ON r.id = j.run_id "
        "WHERE r.id IS NULL",
        "SELECT count(*) FROM experiments e LEFT JOIN strategy_definitions d "
        "ON d.strategy_id = e.strategy_definition_id AND d.version = e.strategy_version "
        "WHERE d.strategy_id IS NULL",
        "SELECT count(*) FROM result_outbox o LEFT JOIN search_runs r ON r.id = o.run_id "
        "LEFT JOIN experiments e ON e.id = o.experiment_id "
        "WHERE r.id IS NULL OR e.id IS NULL",
    ):
        if connection.execute(sa.text(sql)).scalar() != 0:
            raise RuntimeError("research graph has an unowned or missing ancestor")

    op.drop_constraint(
        "uq_strategy_definitions_name_version", "strategy_definitions", type_="unique"
    )
    op.create_unique_constraint(
        "uq_strategy_owner_name_version",
        "strategy_definitions",
        ["owner_id", "name", "version"],
    )
    op.create_unique_constraint(
        "uq_strategy_version_owner",
        "strategy_definitions",
        ["strategy_id", "version", "owner_id"],
    )
    op.create_unique_constraint(
        "uq_search_run_owner", "search_runs", ["id", "owner_id"]
    )
    op.create_unique_constraint(
        "uq_experiment_owner", "experiments", ["id", "owner_id"]
    )
    op.create_foreign_key(
        "fk_experiments_owned_definition",
        "experiments",
        "strategy_definitions",
        ["strategy_definition_id", "strategy_version", "owner_id"],
        ["strategy_id", "version", "owner_id"],
        deferrable=True,
    )
    op.create_foreign_key(
        "fk_jobs_owned_run",
        "jobs",
        "search_runs",
        ["run_id", "owner_id"],
        ["id", "owner_id"],
        ondelete="CASCADE",
        deferrable=True,
    )
    op.create_foreign_key(
        "fk_outbox_owned_run",
        "result_outbox",
        "search_runs",
        ["run_id", "owner_id"],
        ["id", "owner_id"],
        ondelete="RESTRICT",
        deferrable=True,
    )
    op.drop_constraint("result_outbox_experiment_id_fkey", "result_outbox", type_="foreignkey")
    op.create_foreign_key(
        "result_outbox_experiment_id_fkey",
        "result_outbox",
        "experiments",
        ["experiment_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_outbox_owned_experiment",
        "result_outbox",
        "experiments",
        ["experiment_id", "owner_id"],
        ["id", "owner_id"],
        ondelete="RESTRICT",
        deferrable=True,
    )
    op.create_index("ix_search_runs_owner", "search_runs", ["owner_id", "id"])
    op.create_index(
        "ix_experiments_owner_completed",
        "experiments",
        ["owner_id", "completed_at", "id"],
        postgresql_where=sa.text("status = 'completed'"),
    )
    op.create_table(
        "research_attribution_audit",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("old_owner_id", sa.String(128), nullable=False),
        sa.Column("new_owner_id", sa.String(128), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "length(actor) > 0 AND length(reason) > 0 "
            "AND old_owner_id = 'legacy:quarantine' AND new_owner_id <> old_owner_id",
            name="ck_attribution_audit_explicit",
        ),
    )
    op.execute("""
        CREATE FUNCTION reject_research_attribution_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'research attribution audit is immutable'
                USING ERRCODE = '55000';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER research_attribution_immutable
        BEFORE UPDATE OR DELETE ON research_attribution_audit
        FOR EACH ROW EXECUTE FUNCTION reject_research_attribution_mutation()
    """)
    op.execute("""
        CREATE TRIGGER research_attribution_no_truncate
        BEFORE TRUNCATE ON research_attribution_audit
        FOR EACH STATEMENT EXECUTE FUNCTION reject_research_attribution_mutation()
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION reject_strategy_definition_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND current_user = 'lab_migrator'
               AND (to_jsonb(NEW) - 'owner_id') = (to_jsonb(OLD) - 'owner_id')
               AND OLD.owner_id = 'legacy:quarantine'
               AND NEW.owner_id LIKE 'oidc:%' THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'strategy definition versions are immutable'
                USING ERRCODE = '55000';
        END;
        $$
    """)


def downgrade() -> None:
    connection = op.get_bind()
    if any(
        connection.execute(sa.text(f"SELECT EXISTS(SELECT 1 FROM {table})")).scalar()
        for table in (*ROOTS, "research_attribution_audit")
    ):
        raise RuntimeError("cannot discard research owner lineage; use read-only rollback")

    op.execute("DROP TRIGGER research_attribution_no_truncate ON research_attribution_audit")
    op.execute("DROP TRIGGER research_attribution_immutable ON research_attribution_audit")
    op.execute("DROP FUNCTION reject_research_attribution_mutation()")
    op.drop_table("research_attribution_audit")
    op.execute("""
        CREATE OR REPLACE FUNCTION reject_strategy_definition_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'strategy definition versions are immutable'
                USING ERRCODE = '55000';
        END;
        $$
    """)
    op.drop_index("ix_experiments_owner_completed", table_name="experiments")
    op.drop_index("ix_search_runs_owner", table_name="search_runs")
    for table, constraint in (
        ("result_outbox", "fk_outbox_owned_experiment"),
        ("result_outbox", "fk_outbox_owned_run"),
        ("jobs", "fk_jobs_owned_run"),
        ("experiments", "fk_experiments_owned_definition"),
    ):
        op.drop_constraint(constraint, table, type_="foreignkey")
    op.drop_constraint("result_outbox_experiment_id_fkey", "result_outbox", type_="foreignkey")
    op.create_foreign_key(
        "result_outbox_experiment_id_fkey",
        "result_outbox",
        "experiments",
        ["experiment_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("uq_experiment_owner", "experiments", type_="unique")
    op.drop_constraint("uq_search_run_owner", "search_runs", type_="unique")
    op.drop_constraint("uq_strategy_version_owner", "strategy_definitions", type_="unique")
    op.drop_constraint("uq_strategy_owner_name_version", "strategy_definitions", type_="unique")
    op.create_unique_constraint(
        "uq_strategy_definitions_name_version",
        "strategy_definitions",
        ["name", "version"],
    )
    for table in reversed(ROOTS):
        op.drop_column(table, "owner_id")
