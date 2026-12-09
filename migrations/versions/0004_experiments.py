"""Store reproducible experiment inputs, metrics, and closed trades."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_experiments"
down_revision = "0003_candles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "experiments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_hash", sa.String(64), nullable=False),
        sa.Column("strategy_definition_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("strategy_version", sa.Integer(), nullable=False),
        sa.Column("combination", sa.JSON(), nullable=False),
        sa.Column("fees_bps", sa.Float(), nullable=False),
        sa.Column("slippage_bps", sa.Float(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("engine_version", sa.String(32), nullable=False),
        sa.Column("code_revision", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["strategy_definition_id", "strategy_version"],
            ["strategy_definitions.strategy_id", "strategy_definitions.version"],
        ),
    )
    op.create_table(
        "trades",
        sa.Column("experiment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("side", sa.String(8), nullable=False),
        sa.Column("entry_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entry_price", sa.Numeric(), nullable=False),
        sa.Column("exit_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exit_price", sa.Numeric(), nullable=False),
        sa.Column("quantity", sa.Numeric(), nullable=False),
        sa.Column("pnl", sa.Numeric(), nullable=False),
        sa.Column("fees", sa.Numeric(), nullable=False),
        sa.Column("exit_reason", sa.String(24), nullable=False),
        sa.PrimaryKeyConstraint("experiment_id", "seq"),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"]),
    )
    op.execute("GRANT SELECT, INSERT ON experiments, trades TO lab_app")


def downgrade() -> None:
    op.drop_table("trades")
    op.drop_table("experiments")
