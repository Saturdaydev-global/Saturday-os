#!/usr/bin/env bash
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/../.." && pwd)
archive=$(realpath "${1:?Supply verified server ZIP}")
next_archive="${2:-}"
bad_archive="${3:-}"
work=$(mktemp -d)
project="sat-package-$$"
restored="restore-package-$$"
partial="sat-partial-$$"
state="$work/state"
export SAT_STATE_DIR="$state" SAT_PROJECT_NAME="$project"
compose() { docker compose -p "$project" -f "$state/compose.yaml" "$@"; }
cli() { python3 "$work/package/self_host.py" --state "$state" --project "$project" "$@"; }
reject() { if "$@"; then echo "Unexpected success" >&2; exit 1; fi; }
cleanup() {
    for name in "$project" "$restored" "$partial" "restore-tampered-$$"; do
        ids=$(docker ps -aq --filter "label=com.docker.compose.project=$name")
        if [[ -n "$ids" ]]; then docker rm -f $ids >/dev/null || true; fi
        volumes=$(docker volume ls -q --filter "label=com.docker.compose.project=$name")
        if [[ -n "$volumes" ]]; then docker volume rm $volumes >/dev/null || true; fi
        networks=$(docker network ls -q --filter "label=com.docker.compose.project=$name")
        if [[ -n "$networks" ]]; then docker network rm $networks >/dev/null || true; fi
    done
    if mountpoint -q "$work/offsite"; then sudo umount "$work/offsite"; fi
    rm -rf "$work"
}
trap cleanup EXIT
unzip -q "$archive" -d "$work/package"
(cd "$work/package" && sha256sum --strict -c SHA256SUMS)
cli install
cli health
cli admin
cp -a "$state/secrets" "$work/original-secrets"
cp "$state/control/identity" "$work/original-identity"
# Authentication uses a mounted password file, never a command-line value.
compose run --rm -T --no-deps --entrypoint python3 \
    -v "$state/secrets/initial-admin:/run/sat-test-password:ro" odoo - <<'PY'
import json
from pathlib import Path
import urllib.request
password = Path("/run/sat-test-password").read_text().strip()
data = {"jsonrpc": "2.0", "method": "call",
        "params": {"db": "saturday", "login": "admin", "password": password}}
request = urllib.request.Request("http://odoo:8069/web/session/authenticate",
                                data=json.dumps(data).encode(),
                                headers={"Content-Type": "application/json"})
with urllib.request.urlopen(request, timeout=20) as response:
    assert json.load(response).get("result", {}).get("uid"), "Initial admin login failed"
print("Random administrator authenticated")
PY
compose run --rm -T --no-deps --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 < "$root/deployment/smoke_seed.py"
python3 -c 'import secrets; print(secrets.token_hex(32))' > "$work/rotated-admin"
chmod 444 "$work/rotated-admin"
compose run --rm -T --no-deps --entrypoint odoo \
    -v "$work/rotated-admin:/run/sat-test-password:ro" odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
from pathlib import Path
admin = env.ref("base.user_admin")
admin.write({"password": Path("/run/sat-test-password").read_text().strip()})
env.cr.commit()
PY
cli install
cli admin
compose run --rm -T --no-deps --entrypoint python3 \
    -v "$work/rotated-admin:/run/sat-test-password:ro" odoo - <<'PY'
import json
from pathlib import Path
import urllib.request
data = {"jsonrpc": "2.0", "method": "call", "params": {
    "db": "saturday", "login": "admin",
    "password": Path("/run/sat-test-password").read_text().strip()}}
request = urllib.request.Request("http://odoo:8069/web/session/authenticate",
                                data=json.dumps(data).encode(),
                                headers={"Content-Type": "application/json"})
with urllib.request.urlopen(request, timeout=20) as response:
    assert json.load(response).get("result", {}).get("uid"), "Changed administrator password was not preserved"
print("Existing administrator credential survived repeated setup")
PY
compose restart odoo
compose up -d --wait --force-recreate
cli health
diff -qr "$work/original-secrets" "$state/secrets"
cmp "$work/original-identity" "$state/control/identity"
compose run --rm -T --no-deps --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 < "$root/deployment/restore_check.py"
# Concurrent invocation must refuse, not wait and run a second initializer.
flock -n "/tmp/saturday-os-$project.lock" bash -c 'if "$@"; then exit 1; fi' _ \
    python3 "$work/package/self_host.py" --state "$state" --project "$project" install
mv "$state/secrets/pg-password" "$state/secrets/pg-password.saved"
reject cli install
mv "$state/secrets/pg-password.saved" "$state/secrets/pg-password"
cp "$state/control/identity" "$work/identity"
printf '00000000-0000-0000-0000-000000000000\n' > "$work/wrong-identity"
chmod 444 "$work/wrong-identity"
mv "$work/wrong-identity" "$state/control/identity"
reject cli health
chmod 444 "$work/identity"
mv "$work/identity" "$state/control/identity"
cli health

# Deliberately interrupted installation: actual PostgreSQL database exists but
# no module/admin state. Both rerun and application startup must fail closed.
PYTHONPATH="$work/package" python3 - "$work/partial" "$partial" "$work/package" <<'PY'
from pathlib import Path
import sys
from self_host import Installation, verify_bundle
state, project, bundle = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
install = Installation(state, project)
install.create_state(bundle, verify_bundle(bundle))
install.compose("up", "-d", "--wait", "db")
install.provision_database(bundle)
PY
reject python3 "$work/package/self_host.py" --state "$work/partial" --project "$partial" install
reject env SAT_STATE_DIR="$work/partial" SAT_PROJECT_NAME="$partial" \
    docker compose -p "$partial" -f "$work/partial/compose.yaml" run --rm -T --no-deps odoo serve

# A separate mounted filesystem exercises the copy/retention and mount guard.
# This is a disposable tmpfs, not proof of actual encrypted off-server storage.
mkdir -m 700 "$work/local" "$work/offsite" "$work/not-mounted"
reject cli backup-config "$work/local" "$work/not-mounted" 3 3
sudo mount -t tmpfs -o "size=1g,mode=0700,uid=$(id -u),gid=$(id -g)" tmpfs "$work/offsite"
cli backup-config "$work/local" "$work/offsite" 3 3
cli backup
snapshot=$(find "$work/offsite" -maxdepth 1 -type d -name 'saturday-*' | sort | tail -1)
test -n "$snapshot"
diff -qr "$work/local/$(basename "$snapshot")" "$snapshot"
cp -a "$snapshot" "$work/tampered"
printf 'tampered' >> "$work/tampered/database.dump"
reject python3 "$work/package/self_host.py" --state "$work/tampered-state" \
    --project "restore-tampered-$$" restore "$work/tampered"

if [[ -n "$next_archive" ]]; then
    unzip -q "$next_archive" -d "$work/next"
    python3 "$root/deployment/self-host/test_update_transport.py" \
        "$work/package/server_updates.py" "$state" "$project" "$next_archive"
    cli_next() { python3 "$work/next/self_host.py" --state "$state" --project "$project" "$@"; }
    cli_next health
    # Test the real serving container, NOT an ephemeral run with fresh addon files.
    compose exec -T odoo python3 - <<'PY'
from pathlib import Path
root = Path("/mnt/extra-addons/saturday_ops")
assert "Synthetic incremental addon change" in (root / "controllers/operations.py").read_text()
assert any("Stock lookup" in file.read_text() for file in (root / "static/app").rglob("*.js"))
print("Updated backend and frontend files visible inside actual running service")
PY
    cli_next install
    reject cli_next upgrade "$work/next"
    cmp "$work/original-identity" "$state/control/identity"
    diff -qr "$work/original-secrets" "$state/secrets"
    compose run --rm -T --no-deps --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 < "$root/deployment/restore_check.py"
    if [[ -n "$bad_archive" ]]; then
        unzip -q "$bad_archive" -d "$work/bad"
        python3 "$root/deployment/self-host/test_update_transport.py" \
            "$work/next/server_updates.py" "$state" "$project" "$bad_archive" --fail-migration
        test -s "$state/control/maintenance"
        compose run --rm -T --no-deps --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
assert env["ir.config_parameter"].get_param("saturday.ci.failed_upgrade") == "committed"
print("Synthetic failure actually committed to failed database")
PY
        reject cli_next install
        reject cli_next health
        snapshot=$(find "$work/offsite" -maxdepth 1 -type d -name 'saturday-*' | sort | tail -1)
        restore_package="$work/next"
    else
        restore_package="$work/package"
    fi
else
    restore_package="$work/package"
fi
python3 "$restore_package/self_host.py" --state "$work/restored" --project "$restored" rollback "$snapshot"
reject python3 "$restore_package/self_host.py" --state "$work/restored" --project "$restored" restore "$snapshot"
cmp "$work/original-identity" "$work/restored/control/identity"
env SAT_STATE_DIR="$work/restored" SAT_PROJECT_NAME="$restored" \
    docker compose -p "$restored" -f "$work/restored/compose.yaml" run --rm -T --no-deps \
    --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 \
    < "$root/deployment/restore_check.py"
env SAT_STATE_DIR="$work/restored" SAT_PROJECT_NAME="$restored" \
    docker compose -p "$restored" -f "$work/restored/compose.yaml" run --rm -T --no-deps \
    --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
assert not env["ir.config_parameter"].get_param("saturday.ci.failed_upgrade")
print("Failed migration marker absent from isolated recovery")
PY
test -s "$work/restored/control/maintenance"
echo "Generated package fresh/repeat/recreate, private admin, native stock/attachment, lock, refused state, backup and isolated recovery checks passed."
