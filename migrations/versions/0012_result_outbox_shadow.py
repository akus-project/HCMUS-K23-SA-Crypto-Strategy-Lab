"""Store accepted result pointers and independent context shadow watermarks."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012_result_outbox_shadow"
down_revision = "0011_bounded_parallel_search"
branch_labels = None
depends_on = None

CONTEXT = ("symbol", "timeframe", "dataset_start", "dataset_end")


def upgrade() -> None:
    op.create_table(
        "context_revisions",
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_revision", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("historical_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("projected_revision", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("projection_error", sa.Text(), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint(*CONTEXT),
        sa.CheckConstraint(
            "source_revision >= 0 AND projected_revision >= 0 "
            "AND projected_revision <= source_revision "
            "AND historical_count BETWEEN 0 AND source_revision",
            name="ck_context_revisions_ordered",
        ),
    )
    op.create_table(
        "result_outbox",
        sa.Column("event_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("candidate_index", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_revision", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(CONTEXT, [f"context_revisions.{key}" for key in CONTEXT]),
        sa.UniqueConstraint("run_id", "candidate_index", name="uq_result_outbox_run_index"),
        sa.UniqueConstraint(*CONTEXT, "source_revision", name="uq_result_outbox_context_revision"),
        sa.CheckConstraint(
            "candidate_index >= 0 AND source_revision > 0", name="ck_result_outbox_identity"
        ),
    )
    op.create_table(
        "shadow_leaderboard_entries",
        sa.Column("experiment_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(*CONTEXT, "rank", name="uq_shadow_context_rank"),
    )
    op.create_index("ix_shadow_context_rank", "shadow_leaderboard_entries", [*CONTEXT, "rank"])
    op.create_index(
        "ix_experiments_shadow_context",
        "experiments",
        [*CONTEXT, "id"],
        postgresql_where=sa.text("status = 'completed'"),
    )
    op.execute(
        """
        INSERT INTO context_revisions
            (symbol, timeframe, dataset_start, dataset_end, source_revision, historical_count)
        SELECT symbol, timeframe, dataset_start, dataset_end, count(*), count(*)
        FROM experiments WHERE status = 'completed'
        GROUP BY symbol, timeframe, dataset_start, dataset_end
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON context_revisions TO lab_app")
    op.execute("GRANT SELECT, INSERT ON result_outbox TO lab_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON shadow_leaderboard_entries TO lab_app")


def downgrade() -> None:
    connection = op.get_bind()
    if connection.execute(
        sa.text(
            "SELECT EXISTS(SELECT 1 FROM result_outbox) OR "
            "EXISTS(SELECT 1 FROM context_revisions "
            "WHERE source_revision <> historical_count)"
        )
    ).scalar():
        raise RuntimeError("cannot discard committed result revisions during downgrade")
    op.drop_index("ix_experiments_shadow_context", table_name="experiments")
    op.drop_index("ix_shadow_context_rank", table_name="shadow_leaderboard_entries")
    op.drop_table("shadow_leaderboard_entries")
    op.drop_table("result_outbox")
    op.drop_table("context_revisions")
