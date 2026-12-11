"""Persist search state, candidates, and worker claims."""

from alembic import op

revision = "0006_durable_search"
down_revision = "0005_leaderboard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE search_runs (
            id uuid PRIMARY KEY,
            inputs jsonb NOT NULL,
            dataset_hash text NOT NULL,
            status text NOT NULL CHECK (status IN ('running','pausing','paused','completed','failed')),
            tested integer NOT NULL DEFAULT 0,
            failed integer NOT NULL DEFAULT 0,
            best double precision,
            no_improvement integer NOT NULL DEFAULT 0,
            elapsed_seconds double precision NOT NULL DEFAULT 0,
            active_since timestamptz,
            stop_reason text
        )
    """)
    op.execute("""
        CREATE TABLE search_candidates (
            run_id uuid NOT NULL REFERENCES search_runs(id),
            ordinal integer NOT NULL,
            members jsonb NOT NULL,
            experiment_id uuid UNIQUE REFERENCES experiments(id),
            error text,
            PRIMARY KEY (run_id, ordinal),
            UNIQUE (run_id, members),
            CHECK (experiment_id IS NULL OR error IS NULL)
        )
    """)
    op.execute("""
        CREATE TABLE jobs (
            id uuid PRIMARY KEY,
            run_id uuid NOT NULL REFERENCES search_runs(id),
            kind text NOT NULL,
            ordinal integer NOT NULL,
            status text NOT NULL CHECK (status IN ('queued','claimed','done','cancelled')),
            run_after timestamptz NOT NULL DEFAULT clock_timestamp(),
            attempts integer NOT NULL DEFAULT 0,
            locked_at timestamptz,
            lease_until timestamptz,
            token uuid,
            UNIQUE (run_id, kind, ordinal)
        )
    """)
    op.execute("CREATE INDEX jobs_due ON jobs (kind, run_after, id) WHERE status = 'queued'")
    op.execute("CREATE INDEX jobs_leased ON jobs (lease_until) WHERE status = 'claimed'")
    op.execute("GRANT SELECT, INSERT, UPDATE ON search_runs, search_candidates, jobs TO lab_app")


def downgrade() -> None:
    op.execute("DROP TABLE jobs")
    op.execute("DROP TABLE search_candidates")
    op.execute("DROP TABLE search_runs")
