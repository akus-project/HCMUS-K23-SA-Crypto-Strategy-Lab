"""Create sentiment_results and sentiment_snapshots tables for task 3.13."""

import sqlalchemy as sa
from alembic import op

revision = "0010_news_sentiment"
down_revision = "0009_news_collection"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sentiment_results",
        sa.Column(
            "news_id",
            sa.UUID(),
            sa.ForeignKey("news_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("score", sa.Float(precision=53), nullable=False),
        sa.Column("confidence", sa.Float(precision=53), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("score_mapping_version", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("news_id", "model_version", "score_mapping_version"),
        sa.CheckConstraint(
            "label IN ('POSITIVE', 'NEUTRAL', 'NEGATIVE')",
            name="ck_sentiment_results_label",
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_sentiment_results_confidence",
        ),
        sa.CheckConstraint(
            "score >= -1 AND score <= 1",
            name="ck_sentiment_results_score",
        ),
        sa.CheckConstraint(
            "(label <> 'NEUTRAL' OR score = 0)",
            name="ck_sentiment_results_neutral_zero",
        ),
    )
    op.execute("GRANT SELECT, INSERT ON sentiment_results TO lab_app")

    op.create_table(
        "sentiment_snapshots",
        sa.Column("coin", sa.Text(), nullable=False),
        sa.Column("as_of_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_seconds", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("score_mapping_version", sa.Text(), nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False),
        sa.Column("positive_count", sa.Integer(), nullable=False),
        sa.Column("neutral_count", sa.Integer(), nullable=False),
        sa.Column("negative_count", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(precision=53), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("input_hash", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint(
            "coin",
            "as_of_time",
            "window_seconds",
            "model_version",
            "score_mapping_version",
        ),
        sa.CheckConstraint(
            "window_seconds > 0",
            name="ck_sentiment_snapshots_window_positive",
        ),
        sa.CheckConstraint(
            "label IN ('POSITIVE', 'NEUTRAL', 'NEGATIVE')",
            name="ck_sentiment_snapshots_label",
        ),
        sa.CheckConstraint(
            "score >= -1 AND score <= 1",
            name="ck_sentiment_snapshots_score",
        ),
    )
    op.execute("GRANT SELECT, INSERT ON sentiment_snapshots TO lab_app")


def downgrade() -> None:
    op.drop_table("sentiment_snapshots")
    op.drop_table("sentiment_results")
