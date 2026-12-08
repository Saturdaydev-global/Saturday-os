#!/usr/bin/env bash
set -euo pipefail
root=$(pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export COMPOSE_FILE="$root/compose.yaml" COMPOSE_PROJECT_NAME=restore-manifest-test
export PATH="$tmp/bin:$PATH"
mkdir "$tmp/bin" "$tmp/backup"
# Stop at the first Docker invocation: invalid manifests must fail earlier.
printf '#!/bin/sh\ntouch "%s/docker-called"\nexit 97\n' "$tmp" > "$tmp/bin/docker"
chmod +x "$tmp/bin/docker"
cd "$tmp/backup"
printf 'database fixture' > database.dump
printf 'filestore fixture' > filestore.tar.gz
reject_before_docker() {
    rm -f "$tmp/docker-called"
    if bash "$root/deployment/restore.sh" "$tmp/backup" --new-instance; then
        echo "Unexpected successful restore" >&2; exit 1
    fi
    test ! -e "$tmp/docker-called"
}
sha256sum database.dump > SHA256SUMS
reject_before_docker
sha256sum database.dump filestore.tar.gz > SHA256SUMS
printf 'tampered' >> filestore.tar.gz
reject_before_docker
sha256sum database.dump filestore.tar.gz > SHA256SUMS
rm filestore.tar.gz
reject_before_docker
printf 'filestore fixture' > filestore.tar.gz
sha256sum database.dump filestore.tar.gz > SHA256SUMS
# The valid pair must pass checksum validation and reach Docker.
bash "$root/deployment/restore.sh" "$tmp/backup" --new-instance >/dev/null 2>&1 || true
test -e "$tmp/docker-called"
echo "Restore manifest guard: 4 cases passed"
