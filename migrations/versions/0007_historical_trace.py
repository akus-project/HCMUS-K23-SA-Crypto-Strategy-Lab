"""Persist bounded historical trace jobs and immutable artifacts."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_historical_trace"
down_revision = "0006_durable_search_queue"
branch_labels = None
depends_on = None

_MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
_MAX_RETAINED_BYTES = 256 * 1024 * 1024
_MAX_RETAINED_RECORDS = 256


def upgrade() -> None:
    op.create_table(
        "trace_storage_budget",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("reserved_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("retained_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("reserved_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retained_records", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("id = 1", name="ck_trace_budget_singleton"),
        sa.CheckConstraint(
            "reserved_bytes >= 0 AND retained_bytes >= 0 "
            f"AND reserved_bytes + retained_bytes <= {_MAX_RETAINED_BYTES}",
            name="ck_trace_budget_bytes",
        ),
        sa.CheckConstraint(
            "reserved_records >= 0 AND retained_records >= 0 "
            f"AND reserved_records + retained_records <= {_MAX_RETAINED_RECORDS}",
            name="ck_trace_budget_records",
        ),
    )
    op.execute("INSERT INTO trace_storage_budget (id) VALUES (1)")

    op.create_table(
        "trace_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("experiment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("run_after", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("lock_owner", sa.String(128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fencing_token", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result_status", sa.String(16), nullable=True),
        sa.Column("reason", sa.String(64), nullable=True),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("reservation_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("retained_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("record_reserved", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"]),
        sa.UniqueConstraint("experiment_id", name="uq_trace_jobs_experiment"),
        sa.CheckConstraint("generation > 0", name="ck_trace_jobs_generation"),
        sa.CheckConstraint("attempts >= 0", name="ck_trace_jobs_attempts"),
        sa.CheckConstraint("fencing_token >= 0", name="ck_trace_jobs_fencing"),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_trace_jobs_state",
        ),
        sa.CheckConstraint(
            "result_status IS NULL OR result_status IN ('available', 'unavailable', 'failed')",
            name="ck_trace_jobs_result_status",
        ),
        sa.CheckConstraint(
            "(state = 'running' AND lock_owner IS NOT NULL AND lease_expires_at IS NOT NULL) "
            "OR (state <> 'running' AND lock_owner IS NULL AND lease_expires_at IS NULL)",
            name="ck_trace_jobs_lease_matches_state",
        ),
        sa.CheckConstraint(
            f"reservation_bytes IN (0, {_MAX_ARTIFACT_BYTES})",
            name="ck_trace_jobs_reservation",
        ),
        sa.CheckConstraint("retained_bytes >= 0", name="ck_trace_jobs_retained_bytes"),
    )
    op.create_index(
        "uq_trace_jobs_single_active",
        "trace_jobs",
        [sa.text("(true)")],
        unique=True,
        postgresql_where=sa.text("state IN ('queued', 'running')"),
    )
    op.create_index(
        "ix_trace_jobs_claim",
        "trace_jobs",
        ["run_after", "created_at", "id"],
        postgresql_where=sa.text("state = 'queued'"),
    )
    op.create_index(
        "ix_trace_jobs_expired_lease",
        "trace_jobs",
        ["lease_expires_at"],
        postgresql_where=sa.text("state = 'running'"),
    )

    op.create_table(
        "trace_artifacts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("experiment_id", sa.Uuid(as_uuid=True), nullable=False, unique=True),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_hash", sa.String(64), nullable=False),
        sa.Column("page_size", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("point_count", sa.Integer(), nullable=False),
        sa.Column("payload_bytes", sa.BigInteger(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column(
            "published_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"]),
        sa.CheckConstraint("page_size = 1024", name="ck_trace_artifact_page_size"),
        sa.CheckConstraint("page_count > 0", name="ck_trace_artifact_page_count"),
        sa.CheckConstraint("point_count >= 0", name="ck_trace_artifact_point_count"),
        sa.CheckConstraint(
            f"payload_bytes > 0 AND payload_bytes <= {_MAX_ARTIFACT_BYTES}",
            name="ck_trace_artifact_payload_bytes",
        ),
        sa.CheckConstraint("length(dataset_hash) = 64", name="ck_trace_artifact_dataset_hash"),
    )
    op.create_table(
        "trace_candle_pages",
        sa.Column("symbol", sa.String(16), primary_key=True),
        sa.Column("timeframe", sa.String(4), primary_key=True),
        sa.Column("dataset_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("dataset_end", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("dataset_hash", sa.String(64), primary_key=True),
        sa.Column("page_index", sa.Integer(), primary_key=True),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("page_size", sa.Integer(), nullable=False),
        sa.Column("payload_bytes", sa.BigInteger(), nullable=False),
        sa.Column("candles", sa.JSON(), nullable=False),
        sa.CheckConstraint("page_index >= 0", name="ck_trace_candle_page_index"),
        sa.CheckConstraint("page_count > page_index", name="ck_trace_candle_page_count"),
        sa.CheckConstraint("page_size = 1024", name="ck_trace_candle_page_size"),
        sa.CheckConstraint("payload_bytes > 0", name="ck_trace_candle_page_bytes"),
        sa.CheckConstraint("length(dataset_hash) = 64", name="ck_trace_candle_page_hash"),
    )
    op.create_table(
        "trace_point_pages",
        sa.Column("artifact_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("page_index", sa.Integer(), primary_key=True),
        sa.Column("points", sa.JSON(), nullable=False),
        sa.Column("payload_bytes", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["artifact_id"], ["trace_artifacts.id"]),
        sa.CheckConstraint("page_index >= 0", name="ck_trace_point_page_index"),
        sa.CheckConstraint("payload_bytes >= 0", name="ck_trace_point_page_bytes"),
    )
    op.create_table(
        "trace_staging_pages",
        sa.Column("job_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("generation", sa.Integer(), primary_key=True),
        sa.Column("attempt", sa.Integer(), primary_key=True),
        sa.Column("page_index", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_hash", sa.String(64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("page_size", sa.Integer(), nullable=False),
        sa.Column("candles", sa.JSON(), nullable=False),
        sa.Column("points", sa.JSON(), nullable=False),
        sa.Column("candle_payload_bytes", sa.BigInteger(), nullable=False),
        sa.Column("point_payload_bytes", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["trace_jobs.id"], ondelete="CASCADE"),
        sa.CheckConstraint("generation > 0", name="ck_trace_staging_generation"),
        sa.CheckConstraint("attempt > 0", name="ck_trace_staging_attempt"),
        sa.CheckConstraint("page_index >= 0", name="ck_trace_staging_page_index"),
        sa.CheckConstraint("page_count > page_index", name="ck_trace_staging_page_count"),
        sa.CheckConstraint("page_size = 1024", name="ck_trace_staging_page_size"),
        sa.CheckConstraint(
            "candle_payload_bytes > 0 AND point_payload_bytes >= 0",
            name="ck_trace_staging_payload_bytes",
        ),
        sa.CheckConstraint("length(dataset_hash) = 64", name="ck_trace_staging_dataset_hash"),
    )
    op.create_index(
        "ix_trace_staging_generation",
        "trace_staging_pages",
        ["job_id", "generation", "attempt", "page_index"],
    )

    op.execute(
        """
        ALTER TABLE queue_dispatch_state DROP CONSTRAINT ck_queue_dispatch_class;
        ALTER TABLE queue_dispatch_state
            ADD CONSTRAINT ck_queue_dispatch_class
            CHECK (last_job_class IS NULL OR last_job_class IN (
                'search_step', 'candidate_evaluation', 'trace_build'
            ));
        """
    )
    op.execute(
        """
        CREATE FUNCTION reject_published_trace_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'published trace artifacts are immutable'
                USING ERRCODE = '55000';
        END;
        $$
        """
    )
    for table in ("trace_artifacts", "trace_candle_pages", "trace_point_pages"):
        op.execute(
            f"""
            CREATE TRIGGER {table}_immutable
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION reject_published_trace_mutation()
            """
        )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON trace_jobs TO lab_app"
    )
    op.execute(
        "GRANT SELECT, INSERT ON trace_artifacts, trace_candle_pages, trace_point_pages TO lab_app"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON trace_staging_pages TO lab_app"
    )
    op.execute("GRANT SELECT, UPDATE ON trace_storage_budget TO lab_app")
    op.execute(
        "GRANT SELECT, UPDATE ON queue_dispatch_state TO lab_app"
    )


def downgrade() -> None:
    for table in ("trace_artifacts", "trace_candle_pages", "trace_point_pages"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS reject_published_trace_mutation()")
    op.execute(
        "UPDATE queue_dispatch_state SET last_job_class = NULL WHERE last_job_class = 'trace_build'"
    )
    op.execute(
        """
        ALTER TABLE queue_dispatch_state DROP CONSTRAINT ck_queue_dispatch_class;
        ALTER TABLE queue_dispatch_state
            ADD CONSTRAINT ck_queue_dispatch_class
            CHECK (last_job_class IS NULL OR last_job_class IN (
                'search_step', 'candidate_evaluation'
            ));
        """
    )
    op.drop_index("ix_trace_staging_generation", table_name="trace_staging_pages")
    op.drop_table("trace_staging_pages")
    op.drop_table("trace_point_pages")
    op.drop_table("trace_candle_pages")
    op.drop_table("trace_artifacts")
    op.drop_index("ix_trace_jobs_expired_lease", table_name="trace_jobs")
    op.drop_index("ix_trace_jobs_claim", table_name="trace_jobs")
    op.drop_index("uq_trace_jobs_single_active", table_name="trace_jobs")
    op.drop_table("trace_jobs")
    op.drop_table("trace_storage_budget")
