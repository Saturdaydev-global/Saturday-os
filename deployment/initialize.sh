#!/usr/bin/env bash
set -euo pipefail
umask 077
test -n "$COMPOSE_FILE" && test -n "$COMPOSE_PROJECT_NAME" || { echo "Set COMPOSE_FILE and COMPOSE_PROJECT_NAME" >&2; exit 1; }
test "$1" = "--new-installation" || { echo "Pass --new-installation to confirm an empty installation" >&2; exit 1; }
docker compose config --quiet
if docker compose ps --status running --services | grep -qx odoo; then
  echo "Refusing initialization while Odoo is running" >&2; exit 1
fi
docker compose up -d --wait db
existing=$(docker compose exec -T db psql -U odoo -d postgres -Atqc "SELECT 1 FROM pg_database WHERE datname = 'saturday'")
if test "$existing" = 1; then echo "Database saturday already exists; refusing reinitialization" >&2; exit 1; fi
if test -n "$existing"; then echo "Unexpected database inspection response" >&2; exit 1; fi
docker compose exec -T db createdb -U odoo saturday
docker compose run --rm -T odoo odoo -d saturday -i saturday_ops --without-demo=all --workers=0 --max-cron-threads=0 --stop-after-init
echo "Initialized. Start the server privately and change default administrator credentials before exposing a public domain."
