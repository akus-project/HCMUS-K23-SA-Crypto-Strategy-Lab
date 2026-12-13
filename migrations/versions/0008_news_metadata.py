"""Store metadata for the standalone SEC RSS demonstration."""

import sqlalchemy as sa
from alembic import op

revision = "0008_news_metadata"
down_revision = "0007_historical_trace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_items",
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("source", "url"),
    )
    op.execute("GRANT SELECT, INSERT ON news_items TO lab_app")


def downgrade() -> None:
    op.drop_table("news_items")
