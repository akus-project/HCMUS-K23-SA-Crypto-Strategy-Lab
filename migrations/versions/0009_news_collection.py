"""Extend news_items with normalized collection fields for task 3.12."""

import sqlalchemy as sa
from alembic import op

revision = "0009_news_collection"
down_revision = "0008_news_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "news_items",
        sa.Column(
            "id",
            sa.UUID(),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
    )
    op.add_column(
        "news_items",
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "news_items",
        sa.Column(
            "related_coins",
            sa.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
    )
    op.create_unique_constraint("uq_news_items_id", "news_items", ["id"])
    op.create_index("ix_news_items_published_at", "news_items", ["published_at"])


def downgrade() -> None:
    op.drop_index("ix_news_items_published_at", table_name="news_items")
    op.drop_constraint("uq_news_items_id", "news_items", type_="unique")
    op.drop_column("news_items", "related_coins")
    op.drop_column("news_items", "content")
    op.drop_column("news_items", "id")
