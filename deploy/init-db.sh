#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres --set=app_password="$COURSESHELF_DB_PASSWORD" <<'SQL'
CREATE ROLE courseshelf LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE DATABASE courseshelf OWNER courseshelf;
SQL
