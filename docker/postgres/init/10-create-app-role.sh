#!/bin/bash
set -Eeuo pipefail

psql --set=ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=app_password="$DB_PASSWORD" <<'SQL'
CREATE ROLE lab_app LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE crypto_strategy_lab TO lab_app;
GRANT USAGE, CREATE ON SCHEMA public TO lab_app;
SQL
