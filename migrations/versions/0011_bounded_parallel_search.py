"""Persist bounded indexed candidate reservations and staged outcomes."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0011_bounded_parallel_search"
down_revision = "0010_news_sentiment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("search_runs", sa.Column("parallel_window", sa.SmallInteger(), nullable=True))
    op.add_column("search_runs", sa.Column("next_reserved_index", sa.Integer(), nullable=True))
    op.add_column(
        "search_runs",
        sa.Column("run_generation", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("search_runs", sa.Column("stop_before_index", sa.Integer(), nullable=True))
    op.add_column(
        "search_runs", sa.Column("duration_cutoff_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        "ck_search_runs_parallel_window",
        "search_runs",
        "(parallel_window IS NULL AND next_reserved_index IS NULL) OR "
        "(parallel_window BETWEEN 1 AND 4 AND next_reserved_index >= 0)",
    )
    op.create_check_constraint(
        "ck_search_runs_parallel_watermarks",
        "search_runs",
        "next_reserved_index IS NULL OR next_reserved_index >= next_candidate_index",
    )
    op.create_check_constraint(
        "ck_search_runs_run_generation", "search_runs", "run_generation >= 0"
    )
    op.create_check_constraint(
        "ck_search_runs_stop_before_index",
        "search_runs",
        "stop_before_index IS NULL OR stop_before_index >= 0",
    )
    op.add_column("jobs", sa.Column("outcome", JSONB(), nullable=True))
    op.add_column("jobs", sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "jobs", sa.Column("lease_generation", sa.Integer(), nullable=False, server_default="0")
    )
    op.drop_constraint("ck_jobs_state", "jobs", type_="check")
    op.create_check_constraint(
        "ck_jobs_state",
        "jobs",
        "state IN ('queued', 'running', 'succeeded', 'failed', 'discarded')",
    )
    op.create_check_constraint(
        "ck_jobs_lease_generation", "jobs", "lease_generation >= 0"
    )
    op.add_column("queue_dispatch_state", sa.Column("last_run_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("queue_dispatch_state", "last_run_id")
    op.drop_constraint("ck_jobs_lease_generation", "jobs", type_="check")
    op.drop_constraint("ck_jobs_state", "jobs", type_="check")
    op.create_check_constraint(
        "ck_jobs_state", "jobs", "state IN ('queued', 'running', 'succeeded', 'failed')"
    )
    op.drop_column("jobs", "lease_generation")
    op.drop_column("jobs", "evaluated_at")
    op.drop_column("jobs", "outcome")
    op.drop_constraint("ck_search_runs_stop_before_index", "search_runs", type_="check")
    op.drop_constraint("ck_search_runs_run_generation", "search_runs", type_="check")
    op.drop_constraint("ck_search_runs_parallel_watermarks", "search_runs", type_="check")
    op.drop_constraint("ck_search_runs_parallel_window", "search_runs", type_="check")
    op.drop_column("search_runs", "duration_cutoff_at")
    op.drop_column("search_runs", "stop_before_index")
    op.drop_column("search_runs", "run_generation")
    op.drop_column("search_runs", "next_reserved_index")
    op.drop_column("search_runs", "parallel_window")
