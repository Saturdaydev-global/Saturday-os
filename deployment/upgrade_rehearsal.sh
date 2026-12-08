#!/usr/bin/env bash
set -euo pipefail
: "${SAT_QA_DISPOSABLE:?Use a disposable CI instance}"
[[ "$SAT_QA_DISPOSABLE" == 1 ]] || exit 1
: "${RUNNER_TEMP:?}"
: "${SAT_QA_PASSWORD:?}"
: "${DB_PASSWORD:?}"
root=$(pwd)
baseline=f454459b20841f7f11552f7b60aa46187482e9dc
base_dir="$RUNNER_TEMP/sat-upgrade-base"
backup="$RUNNER_TEMP/sat-upgrade-backup"
export SAT_QA_URL=http://127.0.0.1:18069
export SAT_QA_FACTORY_FIXTURE="$RUNNER_TEMP/sat-upgrade-factory.json"
export COMPOSE_PROJECT_NAME=sat-upgrade-base
export COMPOSE_FILE="$base_dir/compose.yaml"
git fetch --no-tags --depth=1 origin "$baseline"
git worktree add --detach "$base_dir" "$baseline"
sed -i 's/saturday-operations:local/saturday-operations:upgrade-base/;s/127.0.0.1:8069:8069/127.0.0.1:18069:8069/' "$COMPOSE_FILE"
# Use the exact same verified PostgreSQL image throughout the rehearsal.
if [[ -n "${POSTGRES_IMAGE:-}" ]]; then
    sed -i 's|image: postgres:16-alpine|image: ${POSTGRES_IMAGE}|' "$COMPOSE_FILE"
fi
cleanup() {
    COMPOSE_PROJECT_NAME=sat-upgrade-base COMPOSE_FILE="$base_dir/compose.yaml" docker compose down -v || true
    COMPOSE_PROJECT_NAME=restore-upgrade-ci COMPOSE_FILE="$RUNNER_TEMP/sat-upgrade-current.yaml" docker compose down -v || true
    COMPOSE_PROJECT_NAME=restore-rollback-ci COMPOSE_FILE="$base_dir/compose.yaml" docker compose down -v || true
    git worktree remove --force "$base_dir" || true
}
trap cleanup EXIT
docker build -t saturday-operations:upgrade-base "$base_dir"
docker compose up -d --wait db
docker compose run --rm odoo odoo -d saturday -i saturday_ops --without-demo=all --workers=0 --max-cron-threads=0 --stop-after-init
docker compose run --rm -T odoo odoo shell -d saturday --no-http < "$base_dir/deployment/smoke_seed.py"
docker compose run --rm -T -e SAT_QA_DISPOSABLE -e SAT_QA_PASSWORD odoo odoo shell -d saturday --no-http < "$base_dir/tests/qa/seed_factory.py" > "$RUNNER_TEMP/sat-upgrade-seed.log"
tail -n 1 "$RUNNER_TEMP/sat-upgrade-seed.log" > "$SAT_QA_FACTORY_FIXTURE"
python -m json.tool "$SAT_QA_FACTORY_FIXTURE" >/dev/null
docker compose up -d --no-build odoo
wait_server() {
    for _ in $(seq 1 60); do
        if curl -fsS --max-time 3 "$SAT_QA_URL/web/login" >/dev/null; then return 0; fi
        sleep 2
    done
    echo "Disposable server did not start" >&2
    return 1
}
wait_server
timeout --kill-after=15s 600s python "$base_dir/tests/qa/test_factory_journey.py"
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < "$base_dir/tests/qa/audit_factory.py"
bash "$base_dir/deployment/backup.sh" "$backup"
docker compose down -v

# Restore the old native database and filestore into a new isolated project.
export COMPOSE_PROJECT_NAME=restore-upgrade-ci
export COMPOSE_FILE="$RUNNER_TEMP/sat-upgrade-current.yaml"
sed 's/127.0.0.1:8069:8069/127.0.0.1:18069:8069/' "$root/compose.yaml" > "$COMPOSE_FILE"
bash "$root/deployment/restore.sh" "$backup" --new-instance
docker compose run --rm -T --no-deps odoo odoo -d saturday -u saturday_ops --workers=0 --max-cron-threads=0 --stop-after-init
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < "$root/deployment/restore_check.py"
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < "$root/tests/qa/audit_factory.py"
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < "$root/deployment/upgrade_check.py" > "$RUNNER_TEMP/sat-upgrade-check.log"
tail -n 1 "$RUNNER_TEMP/sat-upgrade-check.log" > "$RUNNER_TEMP/sat-upgrade-replay.json"
python -m json.tool "$RUNNER_TEMP/sat-upgrade-replay.json" >/dev/null
docker compose up -d --no-build odoo
wait_server
export SAT_QA_UPGRADE_REPLAY="$RUNNER_TEMP/sat-upgrade-replay.json"
PYTHONPATH="$root/tests/qa" python "$root/deployment/upgrade_replay.py"
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < "$root/tests/qa/audit_factory.py"
echo "Existing addon upgrade, native records, filestore and old request replay passed"

# Simulate a failed post-upgrade migration after a committed change. Rebuild
# from the unchanged pre-upgrade backup using the prior image and fresh volumes.
if printf '%s\n' "env['ir.config_parameter'].sudo().set_param('sat.qa.failed_upgrade', '1'); env.cr.commit(); raise RuntimeError('Synthetic migration failure')" | docker compose run --rm -T odoo odoo shell -d saturday --no-http > "$RUNNER_TEMP/sat-failed-upgrade.log" 2>&1; then
    echo "Fault injection did not fail" >&2
    exit 1
fi
grep -q 'RuntimeError: Synthetic migration failure' "$RUNNER_TEMP/sat-failed-upgrade.log"
docker compose down -v
export COMPOSE_PROJECT_NAME=restore-rollback-ci
export COMPOSE_FILE="$base_dir/compose.yaml"
bash "$root/deployment/restore.sh" "$backup" --new-instance
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < "$base_dir/deployment/restore_check.py"
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < "$base_dir/tests/qa/audit_factory.py"
printf '%s\n' "assert not env['ir.config_parameter'].sudo().get_param('sat.qa.failed_upgrade')" | docker compose run --rm -T odoo odoo shell -d saturday --no-http
echo "Synthetic migration failure rollback to prior image, database and filestore passed"
