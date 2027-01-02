"""Add outbox relay leases, single-writer cutover state, and poison quarantine."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018_streams_result_projection"
down_revision = "0017_service_privileges"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("result_outbox", sa.Column("published_at", sa.DateTime(timezone=True)))
    op.add_column("result_outbox", sa.Column("lease_owner", sa.String(128)))
    op.add_column("result_outbox", sa.Column("lease_expires_at", sa.DateTime(timezone=True)))
    op.add_column(
        "result_outbox",
        sa.Column("delivery_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("result_outbox", sa.Column("stream_entry_id", sa.String(64)))
    op.create_index(
        "ix_result_outbox_unpublished",
        "result_outbox",
        ["occurred_at", "event_id"],
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.execute("GRANT UPDATE ON result_outbox TO lab_projector, lab_fixture")
    op.execute("GRANT SELECT, INSERT, DELETE ON leaderboard_entries TO lab_projector")

    op.add_column(
        "context_revisions",
        sa.Column("rank_writer", sa.String(16), nullable=False, server_default="sync"),
    )
    op.create_check_constraint(
        "ck_context_revisions_rank_writer",
        "context_revisions",
        "rank_writer IN ('sync', 'projector')",
    )

    op.create_table(
        "result_outbox_quarantine",
        sa.Column("event_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.String(128), nullable=False),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("dataset_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dataset_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "quarantined_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("redriven_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["event_id"], ["result_outbox.event_id"], ondelete="RESTRICT"),
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON result_outbox_quarantine "
        "TO lab_projector, lab_api, lab_fixture"
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.execute(
        sa.text(
            "SELECT EXISTS(SELECT 1 FROM context_revisions WHERE rank_writer = 'projector') "
            "OR EXISTS(SELECT 1 FROM result_outbox_quarantine)"
        )
    ).scalar():
        raise RuntimeError("cannot discard projector cutover or quarantine state during downgrade")

    op.drop_table("result_outbox_quarantine")
    op.drop_constraint("ck_context_revisions_rank_writer", "context_revisions", type_="check")
    op.drop_column("context_revisions", "rank_writer")
    op.execute("REVOKE UPDATE ON result_outbox FROM lab_projector, lab_fixture")
    op.execute("REVOKE SELECT, INSERT, DELETE ON leaderboard_entries FROM lab_projector")
    op.drop_index("ix_result_outbox_unpublished", table_name="result_outbox")
    for col in (
        "stream_entry_id",
        "delivery_attempts",
        "lease_expires_at",
        "lease_owner",
        "published_at",
    ):
        op.drop_column("result_outbox", col)
