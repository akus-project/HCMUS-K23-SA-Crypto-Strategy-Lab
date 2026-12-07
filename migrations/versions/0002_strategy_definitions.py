"""Create immutable strategy definition storage."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_strategy_definitions"
down_revision = "0001_empty_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_definitions",
        sa.Column("strategy_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("strategy_type", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("params_schema", sa.JSON(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint(
            "strategy_id", "version", name="pk_strategy_definitions"
        ),
        sa.UniqueConstraint(
            "name", "version", name="uq_strategy_definitions_name_version"
        ),
        sa.CheckConstraint(
            "version > 0", name="ck_strategy_definitions_positive_version"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(params_schema::jsonb) = 'object'",
            name="ck_strategy_definitions_schema_object",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(parameters::jsonb) = 'object'",
            name="ck_strategy_definitions_parameters_object",
        ),
    )
    op.execute("""
        CREATE FUNCTION reject_strategy_definition_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'strategy definition versions are immutable'
                USING ERRCODE = '55000';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER strategy_definitions_immutable
        BEFORE UPDATE OR DELETE ON strategy_definitions
        FOR EACH ROW EXECUTE FUNCTION reject_strategy_definition_mutation()
    """)
    op.execute("""
        CREATE TRIGGER strategy_definitions_no_truncate
        BEFORE TRUNCATE ON strategy_definitions
        FOR EACH STATEMENT EXECUTE FUNCTION reject_strategy_definition_mutation()
    """)
    op.execute("GRANT SELECT ON alembic_version TO lab_app")
    op.execute("GRANT SELECT, INSERT ON strategy_definitions TO lab_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT ON alembic_version FROM lab_app")
    op.execute(
        "DROP TRIGGER IF EXISTS strategy_definitions_no_truncate ON strategy_definitions"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS strategy_definitions_immutable ON strategy_definitions"
    )
    op.execute("DROP FUNCTION reject_strategy_definition_mutation()")
    op.drop_table("strategy_definitions")
