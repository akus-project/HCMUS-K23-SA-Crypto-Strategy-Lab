"""Persist normalized nullable-volume candles by market context and open time."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_candles"
down_revision = "0002_strategy_definitions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "candles",
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("open_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("open", sa.Numeric(), nullable=False),
        sa.Column("high", sa.Numeric(), nullable=False),
        sa.Column("low", sa.Numeric(), nullable=False),
        sa.Column("close", sa.Numeric(), nullable=False),
        sa.Column("volume", sa.Numeric(), nullable=True),
        sa.Column("is_final", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("symbol", "timeframe", "open_time", name="pk_candles"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON candles TO lab_app")


def downgrade() -> None:
    op.drop_table("candles")
