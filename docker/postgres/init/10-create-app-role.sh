#!/bin/bash
set -Eeuo pipefail

: "${POSTGRES_DB:?Set POSTGRES_DB}"
: "${POSTGRES_USER:?Set POSTGRES_USER}"
: "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD}"
: "${DB_API_PASSWORD:?Set DB_API_PASSWORD}"
: "${DB_SEARCH_PASSWORD:?Set DB_SEARCH_PASSWORD}"
: "${DB_PROJECTOR_PASSWORD:?Set DB_PROJECTOR_PASSWORD}"
: "${DB_MODEL_PASSWORD:?Set DB_MODEL_PASSWORD}"
: "${DB_MIGRATION_PASSWORD:?Set DB_MIGRATION_PASSWORD}"

psql_args=(
  --set=ON_ERROR_STOP=1
  --username "$POSTGRES_USER"
  --dbname "$POSTGRES_DB"
  --set=db_name="$POSTGRES_DB"
  --set=api_password="$DB_API_PASSWORD"
  --set=search_password="$DB_SEARCH_PASSWORD"
  --set=projector_password="$DB_PROJECTOR_PASSWORD"
  --set=model_password="$DB_MODEL_PASSWORD"
  --set=migrator_password="$DB_MIGRATION_PASSWORD"
)
if [[ -n "${PGHOST:-}" ]]; then
  psql_args+=(--host "$PGHOST")
fi

PGPASSWORD="$POSTGRES_PASSWORD" psql "${psql_args[@]}" <<'SQL'
SELECT format('CREATE ROLE lab_migrator LOGIN PASSWORD %L', :'migrator_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_migrator')
\gexec
ALTER ROLE lab_migrator LOGIN PASSWORD :'migrator_password';

SELECT format('CREATE ROLE lab_api LOGIN PASSWORD %L', :'api_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_api')
\gexec
ALTER ROLE lab_api LOGIN PASSWORD :'api_password';

SELECT format('CREATE ROLE lab_search LOGIN PASSWORD %L', :'search_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_search')
\gexec
ALTER ROLE lab_search LOGIN PASSWORD :'search_password';

SELECT format('CREATE ROLE lab_projector LOGIN PASSWORD %L', :'projector_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_projector')
\gexec
ALTER ROLE lab_projector LOGIN PASSWORD :'projector_password';

SELECT format('CREATE ROLE lab_model LOGIN PASSWORD %L', :'model_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_model')
\gexec
ALTER ROLE lab_model LOGIN PASSWORD :'model_password';

SELECT 'CREATE ROLE lab_app NOLOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_app')
\gexec
ALTER ROLE lab_app NOLOGIN;
ALTER ROLE lab_app PASSWORD NULL;

REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM lab_app, PUBLIC;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM lab_app, PUBLIC;
REVOKE ALL PRIVILEGES ON SCHEMA public FROM lab_app, PUBLIC;
REVOKE ALL PRIVILEGES ON DATABASE :"db_name" FROM PUBLIC, lab_app;

GRANT CONNECT ON DATABASE :"db_name" TO
  lab_migrator, lab_api, lab_search, lab_projector, lab_model;
GRANT TEMP ON DATABASE :"db_name" TO lab_migrator;
ALTER SCHEMA public OWNER TO lab_migrator;
GRANT CREATE, USAGE ON SCHEMA public TO lab_migrator;
GRANT USAGE ON SCHEMA public TO lab_api, lab_search, lab_projector, lab_model;
ALTER TABLE IF EXISTS public.alembic_version OWNER TO lab_migrator;
SQL

if [[ "${ENABLE_TEST_FIXTURE_ROLE:-0}" == "1" ]]; then
  : "${DB_FIXTURE_PASSWORD:?Set DB_FIXTURE_PASSWORD when enabling the test fixture role}"
  PGPASSWORD="$POSTGRES_PASSWORD" psql "${psql_args[@]}" \
    --set=fixture_password="$DB_FIXTURE_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE lab_fixture LOGIN PASSWORD %L', :'fixture_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lab_fixture')
\gexec
ALTER ROLE lab_fixture LOGIN PASSWORD :'fixture_password';
GRANT CONNECT, TEMP ON DATABASE :"db_name" TO lab_fixture;
GRANT USAGE ON SCHEMA public TO lab_fixture;
SQL
fi
