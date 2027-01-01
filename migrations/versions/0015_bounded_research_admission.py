"""Add durable idempotency receipts, rate events, and fair owner dispatch state."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0015_bounded_research_admission"
down_revision = "0014_private_result_delivery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admission_receipts",
        sa.Column("owner_id", sa.String(128), nullable=False),
        sa.Column("command", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column("run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False, server_default="202"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("owner_id", "command", "idempotency_key"),
        sa.ForeignKeyConstraint(["run_id"], ["search_runs.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "length(owner_id) > 0 AND length(command) > 0 AND length(idempotency_key) > 0",
            name="ck_admission_receipt_identity",
        ),
    )
    op.create_index("ix_admission_receipts_expires_at", "admission_receipts", ["expires_at"])

    op.create_table(
        "admission_rate_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("owner_id", sa.String(128), nullable=False),
        sa.Column("bucket", sa.String(32), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_admission_rate_events_owner_bucket_time",
        "admission_rate_events",
        ["owner_id", "bucket", "occurred_at"],
    )

    op.create_table(
        "owner_dispatch_state",
        sa.Column("owner_id", sa.String(128), primary_key=True),
        sa.Column(
            "last_dispatched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.execute("GRANT SELECT, INSERT, UPDATE ON admission_receipts TO lab_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON admission_rate_events TO lab_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE admission_rate_events_id_seq TO lab_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON owner_dispatch_state TO lab_app")


def downgrade() -> None:
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT EXISTS(SELECT 1 FROM admission_receipts)")).scalar():
        raise RuntimeError("cannot discard durable admission receipts during downgrade")
    op.drop_table("owner_dispatch_state")
    op.drop_index("ix_admission_rate_events_owner_bucket_time", table_name="admission_rate_events")
    op.drop_table("admission_rate_events")
    op.drop_index("ix_admission_receipts_expires_at", table_name="admission_receipts")
    op.drop_table("admission_receipts")
