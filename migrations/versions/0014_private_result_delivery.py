"""Scope leaderboard projections, revisions, and WebSocket tickets by owner."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014_private_result_delivery"
down_revision = "0013_research_ownership"
branch_labels = None
depends_on = None

LEGACY = "legacy:quarantine"
CONTEXT = ("symbol", "timeframe", "dataset_start", "dataset_end")
OWNER_CONTEXT = ("owner_id", *CONTEXT)


def _drop_outbox_context_fk(connection: sa.engine.Connection) -> None:
    inspector = sa.inspect(connection)
    for fk in inspector.get_foreign_keys("result_outbox"):
        if fk.get("referred_table") == "context_revisions" and fk.get("name"):
            op.drop_constraint(fk["name"], "result_outbox", type_="foreignkey")


def upgrade() -> None:
    for table in ("leaderboard_entries", "shadow_leaderboard_entries", "context_revisions"):
        op.add_column(
            table,
            sa.Column("owner_id", sa.String(128), nullable=False, server_default=LEGACY),
        )

    op.execute(
        """
        UPDATE leaderboard_entries AS le
        SET owner_id = e.owner_id
        FROM experiments AS e
        WHERE e.id = le.experiment_id
        """
    )
    op.execute(
        """
        UPDATE shadow_leaderboard_entries AS sle
        SET owner_id = e.owner_id
        FROM experiments AS e
        WHERE e.id = sle.experiment_id
        """
    )

    connection = op.get_bind()
    _drop_outbox_context_fk(connection)
    op.drop_constraint("uq_result_outbox_context_revision", "result_outbox", type_="unique")
    op.drop_constraint("context_revisions_pkey", "context_revisions", type_="primary")

    op.execute(
        """
        CREATE TEMP TABLE _prev_context_revisions ON COMMIT DROP AS
        SELECT symbol, timeframe, dataset_start, dataset_end,
               projected_revision, projection_error, last_attempt_at
        FROM context_revisions
        """
    )
    op.execute("DELETE FROM context_revisions")
    op.create_primary_key("context_revisions_pkey", "context_revisions", list(OWNER_CONTEXT))
    op.execute(
        """
        INSERT INTO context_revisions (
            owner_id, symbol, timeframe, dataset_start, dataset_end,
            source_revision, historical_count, projected_revision,
            projection_error, last_attempt_at
        )
        WITH exp_counts AS (
            SELECT owner_id, symbol, timeframe, dataset_start, dataset_end,
                   count(*)::bigint AS completed_count
            FROM experiments
            WHERE status = 'completed'
            GROUP BY owner_id, symbol, timeframe, dataset_start, dataset_end
        ),
        outbox_max AS (
            SELECT owner_id, symbol, timeframe, dataset_start, dataset_end,
                   max(source_revision)::bigint AS max_revision
            FROM result_outbox
            GROUP BY owner_id, symbol, timeframe, dataset_start, dataset_end
        ),
        combined AS (
            SELECT COALESCE(e.owner_id, o.owner_id) AS owner_id,
                   COALESCE(e.symbol, o.symbol) AS symbol,
                   COALESCE(e.timeframe, o.timeframe) AS timeframe,
                   COALESCE(e.dataset_start, o.dataset_start) AS dataset_start,
                   COALESCE(e.dataset_end, o.dataset_end) AS dataset_end,
                   GREATEST(
                       COALESCE(e.completed_count, 0),
                       COALESCE(o.max_revision, 0)
                   ) AS source_revision,
                   LEAST(
                       COALESCE(e.completed_count, 0),
                       GREATEST(COALESCE(e.completed_count, 0), COALESCE(o.max_revision, 0))
                   ) AS historical_count
            FROM exp_counts AS e
            FULL OUTER JOIN outbox_max AS o
              ON o.owner_id = e.owner_id
             AND o.symbol = e.symbol
             AND o.timeframe = e.timeframe
             AND o.dataset_start = e.dataset_start
             AND o.dataset_end = e.dataset_end
        ),
        single_owner_contexts AS (
            SELECT symbol, timeframe, dataset_start, dataset_end
            FROM combined
            GROUP BY symbol, timeframe, dataset_start, dataset_end
            HAVING count(*) = 1
        )
        SELECT c.owner_id, c.symbol, c.timeframe, c.dataset_start, c.dataset_end,
               c.source_revision, c.historical_count,
               CASE
                   WHEN s.symbol IS NOT NULL AND p.projected_revision IS NOT NULL
                   THEN LEAST(p.projected_revision, c.source_revision)
                   ELSE 0
               END AS projected_revision,
               CASE
                   WHEN s.symbol IS NOT NULL THEN p.projection_error
                   ELSE NULL
               END AS projection_error,
               CASE
                   WHEN s.symbol IS NOT NULL THEN p.last_attempt_at
                   ELSE NULL
               END AS last_attempt_at
        FROM combined AS c
        LEFT JOIN single_owner_contexts AS s
          ON s.symbol = c.symbol
         AND s.timeframe = c.timeframe
         AND s.dataset_start = c.dataset_start
         AND s.dataset_end = c.dataset_end
        LEFT JOIN _prev_context_revisions AS p
          ON p.symbol = c.symbol
         AND p.timeframe = c.timeframe
         AND p.dataset_start = c.dataset_start
         AND p.dataset_end = c.dataset_end
        """
    )

    op.create_unique_constraint(
        "uq_result_outbox_context_revision",
        "result_outbox",
        [*OWNER_CONTEXT, "source_revision"],
    )
    op.create_foreign_key(
        "fk_result_outbox_owner_context",
        "result_outbox",
        "context_revisions",
        list(OWNER_CONTEXT),
        list(OWNER_CONTEXT),
    )

    op.drop_constraint("uq_leaderboard_context_rank", "leaderboard_entries", type_="unique")
    op.create_unique_constraint(
        "uq_leaderboard_context_rank",
        "leaderboard_entries",
        [*OWNER_CONTEXT, "rank"],
    )
    op.drop_index("ix_leaderboard_context", table_name="leaderboard_entries")
    op.create_index(
        "ix_leaderboard_context",
        "leaderboard_entries",
        [*OWNER_CONTEXT, "rank"],
    )

    op.drop_constraint("uq_shadow_context_rank", "shadow_leaderboard_entries", type_="unique")
    op.create_unique_constraint(
        "uq_shadow_context_rank",
        "shadow_leaderboard_entries",
        [*OWNER_CONTEXT, "rank"],
    )
    op.drop_index("ix_shadow_context_rank", table_name="shadow_leaderboard_entries")
    op.create_index(
        "ix_shadow_context_rank",
        "shadow_leaderboard_entries",
        [*OWNER_CONTEXT, "rank"],
    )
    op.create_index(
        "ix_experiments_owner_shadow_context",
        "experiments",
        [*OWNER_CONTEXT, "id"],
        postgresql_where=sa.text("status = 'completed'"),
    )

    op.create_table(
        "ws_tickets",
        sa.Column("ticket_hash", sa.String(64), primary_key=True),
        sa.Column("owner_id", sa.String(128), nullable=False),
        sa.Column("audience", sa.String(64), nullable=False, server_default="ws"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_ws_tickets_expires_at", "ws_tickets", ["expires_at"])
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ws_tickets TO lab_app")


def downgrade() -> None:
    connection = op.get_bind()
    if connection.execute(
        sa.text(
            "SELECT EXISTS(SELECT 1 FROM context_revisions WHERE owner_id <> :legacy) "
            "OR EXISTS(SELECT 1 FROM leaderboard_entries WHERE owner_id <> :legacy) "
            "OR EXISTS(SELECT 1 FROM shadow_leaderboard_entries WHERE owner_id <> :legacy)"
        ),
        {"legacy": LEGACY},
    ).scalar():
        raise RuntimeError("cannot discard multi-owner ranking state during downgrade")

    op.drop_index("ix_ws_tickets_expires_at", table_name="ws_tickets")
    op.drop_table("ws_tickets")
    op.drop_index("ix_experiments_owner_shadow_context", table_name="experiments")

    op.drop_index("ix_shadow_context_rank", table_name="shadow_leaderboard_entries")
    op.create_index("ix_shadow_context_rank", "shadow_leaderboard_entries", [*CONTEXT, "rank"])
    op.drop_constraint("uq_shadow_context_rank", "shadow_leaderboard_entries", type_="unique")
    op.create_unique_constraint(
        "uq_shadow_context_rank", "shadow_leaderboard_entries", [*CONTEXT, "rank"]
    )

    op.drop_index("ix_leaderboard_context", table_name="leaderboard_entries")
    op.create_index("ix_leaderboard_context", "leaderboard_entries", [*CONTEXT, "rank"])
    op.drop_constraint("uq_leaderboard_context_rank", "leaderboard_entries", type_="unique")
    op.create_unique_constraint(
        "uq_leaderboard_context_rank", "leaderboard_entries", [*CONTEXT, "rank"]
    )

    op.drop_constraint("fk_result_outbox_owner_context", "result_outbox", type_="foreignkey")
    op.drop_constraint("uq_result_outbox_context_revision", "result_outbox", type_="unique")
    op.drop_constraint("context_revisions_pkey", "context_revisions", type_="primary")
    op.create_primary_key("context_revisions_pkey", "context_revisions", list(CONTEXT))
    op.create_unique_constraint(
        "uq_result_outbox_context_revision", "result_outbox", [*CONTEXT, "source_revision"]
    )
    op.create_foreign_key(
        None,
        "result_outbox",
        "context_revisions",
        list(CONTEXT),
        list(CONTEXT),
    )

    for table in ("context_revisions", "shadow_leaderboard_entries", "leaderboard_entries"):
        op.drop_column(table, "owner_id")
