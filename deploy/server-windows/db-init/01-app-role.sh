#!/bin/sh
# Runs once, on the first start of an empty database volume. The API connects as vms_app (no audit rewrites).
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v pw="$VMS_APP_DB_PASSWORD" <<'SQL'
CREATE ROLE vms_app LOGIN PASSWORD :'pw';
SQL
