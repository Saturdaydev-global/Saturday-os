#!/usr/bin/env bash
set -euo pipefail
: "${COMPOSE_FILE:?Set COMPOSE_FILE}"
: "${COMPOSE_PROJECT_NAME:?Set a NEW isolated restore project name}"
[[ "$COMPOSE_PROJECT_NAME" == restore-* ]] || { echo "Use a new restore-* project"; exit 1; }
source_dir=${1:?Supply backup directory}
[[ "${2:-}" == --new-instance ]] || { echo "Supply --new-instance to confirm isolated restore"; exit 1; }
(
    cd "$source_dir"
    test -s database.dump
    test -s filestore.tar.gz
    # Check the exact required files, not an incomplete or substituted manifest.
    test "$(wc -l < SHA256SUMS)" -eq 2
    grep -Eq '^[0-9a-f]{64}  database\.dump
if [[ -n "$(docker compose ps -aq)" ]]; then
  echo "Project already has containers; use a fresh project" >&2
  exit 1
fi
if [[ -n "$(docker volume ls -q --filter label=com.docker.compose.project="$COMPOSE_PROJECT_NAME")" ]]; then
  echo "Project already has volumes; use a fresh project" >&2
  exit 1
fi
docker compose up -d --wait db
docker compose exec -T db createdb -U odoo saturday
docker compose exec -T db pg_restore -U odoo --exit-on-error --no-owner -d saturday < "$source_dir/database.dump"
docker compose run --rm -T --no-deps --entrypoint sh odoo -c 'test ! -e /var/lib/odoo/filestore/saturday && tar -xzf - -C /var/lib/odoo' < "$source_dir/filestore.tar.gz"
echo "Restore staged. Start Odoo only on an isolated test network; inspect data before any cutover."
 SHA256SUMS
    grep -Eq '^[0-9a-f]{64}  filestore\.tar\.gz
if [[ -n "$(docker compose ps -aq)" ]]; then
  echo "Project already has containers; use a fresh project" >&2
  exit 1
fi
if [[ -n "$(docker volume ls -q --filter label=com.docker.compose.project="$COMPOSE_PROJECT_NAME")" ]]; then
  echo "Project already has volumes; use a fresh project" >&2
  exit 1
fi
docker compose up -d --wait db
docker compose exec -T db createdb -U odoo saturday
docker compose exec -T db pg_restore -U odoo --exit-on-error --no-owner -d saturday < "$source_dir/database.dump"
docker compose run --rm -T --no-deps --entrypoint sh odoo -c 'test ! -e /var/lib/odoo/filestore/saturday && tar -xzf - -C /var/lib/odoo' < "$source_dir/filestore.tar.gz"
echo "Restore staged. Start Odoo only on an isolated test network; inspect data before any cutover."
 SHA256SUMS
    sha256sum --strict -c SHA256SUMS
)
if [[ -n "$(docker compose ps -aq)" ]]; then
  echo "Project already has containers; use a fresh project" >&2
  exit 1
fi
if [[ -n "$(docker volume ls -q --filter label=com.docker.compose.project="$COMPOSE_PROJECT_NAME")" ]]; then
  echo "Project already has volumes; use a fresh project" >&2
  exit 1
fi
docker compose up -d --wait db
docker compose exec -T db createdb -U odoo saturday
docker compose exec -T db pg_restore -U odoo --exit-on-error --no-owner -d saturday < "$source_dir/database.dump"
docker compose run --rm -T --no-deps --entrypoint sh odoo -c 'test ! -e /var/lib/odoo/filestore/saturday && tar -xzf - -C /var/lib/odoo' < "$source_dir/filestore.tar.gz"
echo "Restore staged. Start Odoo only on an isolated test network; inspect data before any cutover."
