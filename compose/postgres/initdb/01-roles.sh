#!/bin/sh
# First start of an empty data directory only (the postgres image runs /docker-entrypoint-initdb.d once).
# Creates the two login roles; their passwords are read from compose secrets and never printed or logged.
#   qd_api       owns the read-model schema and may create tables in public (it migrates on `serve`)
#   qd_research  read-only on that schema
#   qd_execution owns the lease schema (one lease per account, with a fencing token)
set -eu
api_pw=$(cat /run/secrets/api_db_password)
research_pw=$(cat /run/secrets/research_db_password)
execution_pw=$(cat /run/secrets/qd_execution_db_password)
psql -v ON_ERROR_STOP=1 -q --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v api_pw="$api_pw" -v research_pw="$research_pw" -v execution_pw="$execution_pw" <<'SQL'
\set QUIET on
SET log_statement = 'none';
CREATE ROLE qd_api LOGIN PASSWORD :'api_pw';
CREATE ROLE qd_research LOGIN PASSWORD :'research_pw';
CREATE ROLE qd_execution LOGIN PASSWORD :'execution_pw';
CREATE SCHEMA lease AUTHORIZATION qd_execution;
CREATE SCHEMA readmodel AUTHORIZATION qd_api;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
-- The api migrates its own tables on `serve` (DDL in public and readmodel); research reads them.
GRANT USAGE, CREATE ON SCHEMA public TO qd_api;
GRANT USAGE ON SCHEMA public TO qd_research;
ALTER DEFAULT PRIVILEGES FOR ROLE qd_api IN SCHEMA public GRANT SELECT ON TABLES TO qd_research;
GRANT USAGE ON SCHEMA readmodel TO qd_research;
ALTER DEFAULT PRIVILEGES FOR ROLE qd_api IN SCHEMA readmodel GRANT SELECT ON TABLES TO qd_research;
SQL
