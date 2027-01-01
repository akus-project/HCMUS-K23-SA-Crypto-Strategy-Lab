"""Add leased classification jobs for the isolated model worker."""

import sqlalchemy as sa
from alembic import op

revision = "0016_classification_jobs"
down_revision = "0015_bounded_research_admission"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "classification_jobs",
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "news_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("news_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("score_mapping_version", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "lease_generation", sa.BigInteger(), nullable=False, server_default="0"
        ),
        sa.Column(
            "run_after",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("lock_owner", sa.Text(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "news_id",
            "model_version",
            "score_mapping_version",
            name="uq_classification_jobs_identity",
        ),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_classification_jobs_state",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_classification_jobs_attempts"),
        sa.CheckConstraint(
            "lease_generation >= 0", name="ck_classification_jobs_lease_generation"
        ),
        sa.CheckConstraint(
            "(state = 'running') = "
            "(lock_owner IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name="ck_classification_jobs_running_lease",
        ),
    )
    op.create_index(
        "ix_classification_jobs_ready",
        "classification_jobs",
        ["model_version", "score_mapping_version", "state", "run_after", "created_at"],
    )
    op.create_index(
        "ix_classification_jobs_lease",
        "classification_jobs",
        ["model_version", "score_mapping_version", "state", "lease_expires_at"],
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON classification_jobs TO lab_app")


def downgrade() -> None:
    op.drop_index("ix_classification_jobs_lease", table_name="classification_jobs")
    op.drop_index("ix_classification_jobs_ready", table_name="classification_jobs")
    op.drop_table("classification_jobs")
