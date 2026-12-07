#!/bin/bash
set -Eeuo pipefail

psql_args=(
  --set=ON_ERROR_STOP=1
  --username "$POSTGRES_USER"
  --dbname "$POSTGRES_DB"
  --set=app_password="$DB_PASSWORD"
  --set=migrator_password="$DB_MIGRATION_PASSWORD"
)
if [[ -n "${PGHOST:-}" ]]; then
  psql_args+=(--host "$PGHOST")
fi

PGPASSWORD="$POSTGRES_PASSWORD" psql "${psql_args[@]}" <<'SQL'
SELECT format('CREATE ROLE lab_app LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_app')
\gexec
ALTER ROLE lab_app LOGIN PASSWORD :'app_password';

SELECT format('CREATE ROLE lab_migrator LOGIN PASSWORD %L', :'migrator_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_migrator')
\gexec
ALTER ROLE lab_migrator LOGIN PASSWORD :'migrator_password';

GRANT CONNECT ON DATABASE crypto_strategy_lab TO lab_app, lab_migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, lab_app;
ALTER SCHEMA public OWNER TO lab_migrator;
GRANT CREATE ON SCHEMA public TO lab_migrator;
ALTER TABLE IF EXISTS public.alembic_version OWNER TO lab_migrator;
GRANT USAGE ON SCHEMA public TO lab_app;
SQL
