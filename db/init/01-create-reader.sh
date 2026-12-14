#!/usr/bin/env bash

set -euo pipefail

psql \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=reader_password="$SALES_READER_PASSWORD" \
    --set=ON_ERROR_STOP=1 <<'SQL'

CREATE ROLE sales_reader
    LOGIN
    PASSWORD :'reader_password';

GRANT CONNECT ON DATABASE enterprise_sales TO sales_reader;

SQL
