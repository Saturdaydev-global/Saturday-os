#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${COMPOSE_FILE:?Set COMPOSE_FILE to the approved compose file}"
: "${COMPOSE_PROJECT_NAME:?Set COMPOSE_PROJECT_NAME to the exact deployment}"
destination=${1:?Supply new backup directory}
mkdir -m 700 -- "$destination"
docker compose config --quiet
running=$(docker compose ps --status running --services)
if ! grep -qx odoo <<< "$running"; then
  echo "Odoo must be running at backup start" >&2
  exit 1
fi
docker compose stop odoo
trap 'docker compose start odoo' EXIT
docker compose exec -T db pg_dump -U odoo -Fc saturday > "$destination/database.dump"
docker compose run --rm -T --no-deps --entrypoint tar odoo -C /var/lib/odoo -czf - filestore/saturday > "$destination/filestore.tar.gz"
test -s "$destination/database.dump"
test -s "$destination/filestore.tar.gz"
(cd "$destination" && sha256sum database.dump filestore.tar.gz > SHA256SUMS)
echo "Backup created. Copy to encrypted offsite storage and rehearse restore."
