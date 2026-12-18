#!/usr/bin/env bash
# Create every table of the Glue database "tidemark" (it is empty after a fresh deploy).
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/run_athena.py sql/ddl/01_landing_tables.sql
python3 scripts/run_athena.py sql/ddl/03_iceberg_tables.sql
echo "Tables ready. After each replay: python3 scripts/run_athena.py sql/ddl/02_repair_partitions.sql"
