#!/usr/bin/env bash
set -euo pipefail
umask 077
work=$(mktemp -d)
core_project="sat-ext-core-$$"
ext_project="sat-ext-installed-$$"
export SAT_QA_DISPOSABLE=1 SAT_QA_PASSWORD="ci-only-extension-test-password"
cleanup() {
    result=$?
    if [[ "$result" != 0 && -f "$work/ext-state/compose.yaml" ]]; then
        SAT_STATE_DIR="$work/ext-state" SAT_PROJECT_NAME="$ext_project" docker compose -p "$ext_project" -f "$work/ext-state/compose.yaml" logs --no-color --tail 100 odoo || true
        for id in $(docker ps -aq --filter "label=com.docker.compose.project=$ext_project" --filter "label=com.docker.compose.service=odoo"); do
            docker inspect --format '{{json .State}}' "$id" || true
        done
    fi
    for name in "$core_project" "$ext_project"; do
        ids=$(docker ps -aq --filter "label=com.docker.compose.project=$name")
        if [[ -n "$ids" ]]; then docker rm -f $ids >/dev/null || true; fi
        volumes=$(docker volume ls -q --filter "label=com.docker.compose.project=$name")
        if [[ -n "$volumes" ]]; then docker volume rm $volumes >/dev/null || true; fi
        networks=$(docker network ls -q --filter "label=com.docker.compose.project=$name")
        if [[ -n "$networks" ]]; then docker network rm $networks >/dev/null || true; fi
    done
    docker rm -f sat-ext-registry >/dev/null 2>&1 || true
    if mountpoint -q "$work/offsite"; then sudo umount "$work/offsite"; fi
    rm -rf "$work"
}
trap cleanup EXIT
docker run -d --name sat-ext-registry -p 127.0.0.1:5000:5000 registry:2
docker pull postgres:16-alpine
postgres=$(docker image inspect postgres:16-alpine --format '{{index .RepoDigests 0}}')
version=$(node -p "require('./frontend/package.json').version")
revision=$(git rev-parse HEAD)
package() {
    local tag=$1 image=$2
    docker tag "$image" "localhost:5000/sat-ext:$tag"
    docker push "localhost:5000/sat-ext:$tag"
    ref=$(docker image inspect "localhost:5000/sat-ext:$tag" --format '{{range .RepoDigests}}{{println .}}{{end}}' | grep '^localhost:5000/sat-ext@sha256:' | head -1)
    test -n "$ref"
    python3 deployment/self-host/build_bundle.py "$work/$tag.zip" --version "$version" \
        --revision "$revision" --app "$ref" --postgres "$postgres"
    unzip -q "$work/$tag.zip" -d "$work/$tag"
}
docker build --build-arg RELEASE_VERSION="$version" --build-arg VCS_REF="$revision" -t sat-ext-core:local .
package core sat-ext-core:local
core_ref=$ref
metadata() {
    python3 -c 'import json,sys; print(json.dumps({"sat_ext_reference":json.load(open(sys.argv[1]))},separators=(",",":")))' "$1"
}
docker build -f extensions/reference/Dockerfile --build-arg CORE_IMAGE="$core_ref" \
    --build-arg EXTENSIONS_JSON="$(metadata extensions/reference/sat_ext_reference/saturday-extension.json)" \
    -t sat-ext-v1:local .
package reference-v1 sat-ext-v1:local
mkdir "$work/v2-source"
git archive HEAD | tar -x -C "$work/v2-source"
sed -i 's/19.0.1.0.0/19.0.1.1.0/' "$work/v2-source/extensions/reference/sat_ext_reference/__manifest__.py"
sed -i 's/"1.0.0"/"1.1.0"/' "$work/v2-source/extensions/reference/sat_ext_reference/saturday-extension.json"
docker build -f "$work/v2-source/extensions/reference/Dockerfile" --build-arg CORE_IMAGE="$core_ref" \
    --build-arg EXTENSIONS_JSON="$(metadata "$work/v2-source/extensions/reference/sat_ext_reference/saturday-extension.json")" \
    -t sat-ext-v2:local "$work/v2-source"
package reference-v2 sat-ext-v2:local

core_cli() { python3 "$work/core/self_host.py" --state "$work/core-state" --project "$core_project" "$@"; }
ext_cli() { python3 "$work/core/self_host.py" --state "$work/ext-state" --project "$ext_project" "$@"; }
ext_compose() { SAT_STATE_DIR="$work/ext-state" SAT_PROJECT_NAME="$ext_project" docker compose -p "$ext_project" -f "$work/ext-state/compose.yaml" "$@"; }
core_compose() { SAT_STATE_DIR="$work/core-state" SAT_PROJECT_NAME="$core_project" docker compose -p "$core_project" -f "$work/core-state/compose.yaml" "$@"; }
reject() { if "$@"; then echo "Unexpected success" >&2; exit 1; fi; }
core_cli install
ext_cli install
for prefix in core ext; do
    "$prefix"_compose run --rm -T --no-deps -e SAT_QA_DISPOSABLE -e SAT_QA_PASSWORD \
        --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
import os
from odoo.tests.common import new_test_user
assert os.environ["SAT_QA_DISPOSABLE"] == "1"
user = new_test_user(env, login="qa_plain", groups="base.group_user,stock.group_stock_user",
                     company_id=env.company.id)
user.write({"password": os.environ["SAT_QA_PASSWORD"]})
env["res.partner"].create({"name":"QA Preserved Contact", "company_id":env.company.id})
env.cr.commit()
PY
done
mkdir -m 700 "$work/local" "$work/offsite"
sudo mount -t tmpfs -o "size=1g,mode=0700,uid=$(id -u),gid=$(id -g)" tmpfs "$work/offsite"
ext_cli backup-config "$work/local" "$work/offsite" 4 4
mount_name() {
    local id
    id=$(ext_compose ps -q "$1")
    docker inspect --format '{{range .Mounts}}{{if eq .Destination "'"$2"'"}}{{.Name}}{{end}}{{end}}' "$id"
}
old_addons=$(mount_name odoo /mnt/extra-addons)
old_files=$(mount_name odoo /var/lib/odoo)
old_db=$(mount_name db /var/lib/postgresql/data)
test -n "$old_addons" && test -n "$old_files" && test -n "$old_db"
ext_cli extensions "$work/reference-v1"
ext_cli health
test "$(mount_name odoo /mnt/extra-addons)" != "$old_addons"
test "$(mount_name odoo /var/lib/odoo)" = "$old_files"
test "$(mount_name db /var/lib/postgresql/data)" = "$old_db"
echo "Replaced stale anonymous addon volume, retained named business volumes"
ext_compose run --rm -T --no-deps -e SAT_QA_DISPOSABLE -e SAT_QA_PASSWORD \
    --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
import os
from odoo.tests.common import new_test_user
assert os.environ["SAT_QA_DISPOSABLE"] == "1"
env.company.sat_reference_enabled = True
user = new_test_user(env, login="qa_extension", groups="base.group_user,sat_ext_reference.group_reference_user",
                     company_id=env.company.id)
user.write({"password": os.environ["SAT_QA_PASSWORD"]})
partner = env["res.partner"].search([("name","=","QA Preserved Contact")])
assert len(partner) == 1
partner.sat_reference_label = "Synthetic reference"
foreign = env["res.company"].create({"name":"QA Foreign Extension Company"})
env["res.partner"].create({"name":"QA Foreign Contact","company_id":foreign.id,
                           "sat_reference_label":"Foreign reference"})
env.cr.commit()
PY
origin() {
    local id
    id=$("$1"_compose ps -q odoo)
    docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$id"
}
python3 deployment/self-host/test_extension_browser.py "$(origin core)" "$(origin ext)" active
old_addons=$(mount_name odoo /mnt/extra-addons)
ext_cli extensions "$work/reference-v2"
ext_cli health
test "$(mount_name odoo /mnt/extra-addons)" != "$old_addons"
test "$(mount_name odoo /var/lib/odoo)" = "$old_files"
test "$(mount_name db /var/lib/postgresql/data)" = "$old_db"
reject ext_cli extensions "$work/reference-v1"
reject ext_cli extensions "$work/core"
reject ext_cli extensions "$work/reference-v2"
ext_compose run --rm -T --no-deps --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
module = env["ir.module.module"].search([("name","=","sat_ext_reference")])
assert module.state == "installed" and module.latest_version == "19.0.1.1.0"
partner = env["res.partner"].search([("name","=","QA Preserved Contact")])
assert len(partner) == 1 and partner.sat_reference_label == "Synthetic reference"
assert env.company.sat_reference_enabled
env.cr.commit()
print("Native independent extension upgrade preserved contact and activation")
PY
python3 deployment/self-host/test_extension_browser.py "$(origin core)" "$(origin ext)" active
ext_compose run --rm -T --no-deps --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
env.company.sat_reference_enabled = False
assert env["res.partner"].search([("name","=","QA Preserved Contact")]).sat_reference_label == "Synthetic reference"
env.cr.commit()
PY
python3 deployment/self-host/test_extension_browser.py "$(origin core)" "$(origin ext)" inactive
echo "Native extension install, upgrade, permission, deactivation, data and independent deployment verified"
