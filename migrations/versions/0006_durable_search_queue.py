"""Persist bounded search progress and claimable jobs."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_durable_search_queue"
down_revision = "0005_leaderboard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "search_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("seed", sa.BigInteger(), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("limits", sa.JSON(), nullable=False),
        sa.Column("tested", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("best_score", sa.Float(), nullable=True),
        sa.Column("no_improvement", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_candidate_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_candidate_index", sa.Integer(), nullable=True),
        sa.Column("stop_reason", sa.String(32), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active_seconds", sa.Float(), nullable=False, server_default="0"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'pause_requested', 'paused', 'completed', 'failed')",
            name="ck_search_runs_state",
        ),
        sa.CheckConstraint("tested >= 0", name="ck_search_runs_tested_nonnegative"),
        sa.CheckConstraint("failure_count >= 0", name="ck_search_runs_failures_nonnegative"),
        sa.CheckConstraint("no_improvement >= 0", name="ck_search_runs_no_improvement_nonnegative"),
        sa.CheckConstraint(
            "next_candidate_index >= 0", name="ck_search_runs_candidate_index_nonnegative"
        ),
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_class", sa.String(32), nullable=False),
        sa.Column("candidate_index", sa.Integer(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "run_after", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("lock_owner", sa.String(128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["search_runs.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "job_class IN ('search_step', 'candidate_evaluation')", name="ck_jobs_class"
        ),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'succeeded', 'failed')", name="ck_jobs_state"
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_jobs_attempts_nonnegative"),
        sa.CheckConstraint(
            "(state = 'running' AND lock_owner IS NOT NULL AND lease_expires_at IS NOT NULL) "
            "OR (state <> 'running' AND lock_owner IS NULL AND lease_expires_at IS NULL)",
            name="ck_jobs_lease_matches_state",
        ),
        sa.UniqueConstraint(
            "run_id", "candidate_index", "job_class", name="uq_jobs_run_candidate_class"
        ),
    )
    op.create_index(
        "ix_jobs_claim",
        "jobs",
        ["job_class", "run_after", "created_at", "id"],
        postgresql_where=sa.text("state = 'queued'"),
    )
    op.create_index(
        "ix_jobs_expired_lease",
        "jobs",
        ["lease_expires_at"],
        postgresql_where=sa.text("state = 'running'"),
    )
    op.create_index("ix_jobs_run_id", "jobs", ["run_id", "created_at"])
    op.create_index(
        "uq_jobs_active_search_step",
        "jobs",
        ["run_id"],
        unique=True,
        postgresql_where=sa.text("job_class = 'search_step' AND state IN ('queued', 'running')"),
    )
    op.create_table(
        "queue_dispatch_state",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("last_job_class", sa.String(32), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_queue_dispatch_singleton"),
        sa.CheckConstraint(
            "last_job_class IS NULL OR last_job_class IN ('search_step', 'candidate_evaluation')",
            name="ck_queue_dispatch_class",
        ),
    )
    op.execute("INSERT INTO queue_dispatch_state (id, last_job_class) VALUES (1, NULL)")
    op.execute("GRANT SELECT, INSERT, UPDATE ON search_runs, jobs TO lab_app")
    op.execute("GRANT SELECT, UPDATE ON queue_dispatch_state TO lab_app")


def downgrade() -> None:
    op.drop_table("queue_dispatch_state")
    op.drop_index("uq_jobs_active_search_step", table_name="jobs")
    op.drop_index("ix_jobs_run_id", table_name="jobs")
    op.drop_index("ix_jobs_expired_lease", table_name="jobs")
    op.drop_index("ix_jobs_claim", table_name="jobs")
    op.drop_table("jobs")
    op.drop_table("search_runs")
