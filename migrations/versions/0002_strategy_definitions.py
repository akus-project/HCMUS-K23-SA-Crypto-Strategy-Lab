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
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("strategy_id", "version", name="pk_strategy_definitions"),
    )


def downgrade() -> None:
    op.drop_table("strategy_definitions")
