#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<SQL
CREATE ROLE flow_svc_rw LOGIN PASSWORD '${FLOW_DB_PASSWORD}';
CREATE ROLE file_svc_rw LOGIN PASSWORD '${FILE_DB_PASSWORD}';
CREATE DATABASE flow_db OWNER flow_svc_rw ENCODING 'UTF8';
CREATE DATABASE file_db OWNER file_svc_rw ENCODING 'UTF8';
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname flow_db <<'SQL'
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname file_db <<'SQL'
CREATE EXTENSION IF NOT EXISTS pg_trgm;
SQL

psql -v ON_ERROR_STOP=1 --username flow_svc_rw --dbname flow_db \
  --file /schema/02-flow-schema.sql
psql -v ON_ERROR_STOP=1 --username file_svc_rw --dbname file_db \
  --file /schema/03-file-schema.sql
