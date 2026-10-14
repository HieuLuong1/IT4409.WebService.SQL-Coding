#!/bin/sh
# Tạo role sandbox_runner quyền tối thiểu để chạy SQL của sinh viên.
# Chỉ chạy MỘT LẦN khi volume dữ liệu sandbox còn trống.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v runner_pw="$SANDBOX_RUNNER_PASSWORD" -v dbname="$POSTGRES_DB" <<'EOSQL'
CREATE ROLE sandbox_runner LOGIN PASSWORD :'runner_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 40;
REVOKE ALL ON DATABASE :"dbname" FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE :"dbname" TO sandbox_runner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER ROLE sandbox_runner SET statement_timeout = '5s';
ALTER ROLE sandbox_runner SET idle_in_transaction_session_timeout = '15s';
EOSQL
