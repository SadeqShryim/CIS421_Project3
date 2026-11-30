#!/usr/bin/env bash
# Rebuild the database from scratch and load schema, users and data, without
# running the queries. Use this right before a live demo so the database is in
# exactly the state the report's results were produced from.
set -euo pipefail
cd "$(dirname "$0")/.."
LOAD_ONLY=1 bash scripts/run_all.sh
