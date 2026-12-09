"""Store ranked experiment read-model rows."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_leaderboard"
down_revision = "0004_experiments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "leaderboard_entries",
        sa.Column("experiment_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "symbol", "timeframe", "dataset_start", "dataset_end", "rank",
            name="uq_leaderboard_context_rank",
        ),
        sa.CheckConstraint("rank > 0", name="ck_leaderboard_positive_rank"),
    )
    op.create_index(
        "ix_leaderboard_context",
        "leaderboard_entries",
        ["symbol", "timeframe", "dataset_start", "dataset_end", "rank"],
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON leaderboard_entries TO lab_app")


def downgrade() -> None:
    op.drop_index("ix_leaderboard_context", table_name="leaderboard_entries")
    op.drop_table("leaderboard_entries")
