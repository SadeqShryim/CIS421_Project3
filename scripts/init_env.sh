#!/usr/bin/env bash
# Create .env from .env.example with fresh random passwords.
# Safe to re-run: an existing .env is left alone unless --force is given.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env && "${1:-}" != "--force" ]]; then
  echo ".env already exists (use --force to regenerate)."
  exit 0
fi

rand() {
  # 24 alphanumeric characters; no quotes or symbols, so it is safe in SQL and shell.
  LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24
}

project="${COMPOSE_PROJECT_NAME:-cis421}"
port="${MYSQL_PORT:-3306}"

{
  echo "COMPOSE_PROJECT_NAME=${project}"
  echo "MYSQL_PORT=${port}"
  echo "MYSQL_ROOT_PASSWORD=$(rand)"
  echo "ADMIN_PASSWORD=$(rand)"
  echo "APP_PASSWORD=$(rand)"
  echo "ANALYST_PASSWORD=$(rand)"
  echo "DEMO_PASSWORD=$(rand)"
} > .env

echo "Wrote .env with random passwords (project=${project}, port=${port})."
