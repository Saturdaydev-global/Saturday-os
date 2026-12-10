#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${COMPOSE_FILE:?Set COMPOSE_FILE to the approved compose file}"
: "${COMPOSE_PROJECT_NAME:?Set COMPOSE_PROJECT_NAME to the exact deployment}"
destination=${1:?Supply new backup directory}
keep_stopped=${2:-}
[[ -z "$keep_stopped" || "$keep_stopped" == --keep-stopped ]] || exit 1
mkdir -m 700 -- "$destination"
docker compose config --quiet
running=$(docker compose ps --status running --services)
if ! grep -qx odoo <<< "$running"; then
  echo "Odoo must be running at backup start" >&2
  exit 1
fi
restart_on_exit() {
    status=$?
    if [[ "$keep_stopped" == --keep-stopped ]]; then exit "$status"; fi
    if ! docker compose start odoo; then
        echo "Backup failed to restart Odoo; operator intervention required." >&2
        exit 1
    fi
    exit "$status"
}
trap restart_on_exit EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
docker compose stop odoo
docker compose exec -T db pg_dump -U odoo -Fc saturday > "$destination/database.dump"
docker compose run --rm -T --no-deps --entrypoint tar odoo -C /var/lib/odoo -czf - filestore/saturday > "$destination/filestore.tar.gz"
test -s "$destination/database.dump"
test -s "$destination/filestore.tar.gz"
(cd "$destination" && sha256sum database.dump filestore.tar.gz > SHA256SUMS)
if [[ "$keep_stopped" != --keep-stopped ]]; then docker compose start odoo; fi
trap - EXIT TERM INT
echo "Backup created. Verify and mirror the complete pair."
