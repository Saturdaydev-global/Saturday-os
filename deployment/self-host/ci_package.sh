#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d)
trap 'docker rm -f saturday-test-registry >/dev/null 2>&1 || true; rm -rf "$work"' EXIT
docker run -d --name saturday-test-registry -p 127.0.0.1:5000:5000 registry:2
docker pull postgres:16-alpine
postgres=$(docker image inspect postgres:16-alpine --format '{{index .RepoDigests 0}}')
version=$(node -p "require('./frontend/package.json').version")
next=$(python3 -c 'import sys; a,b,c=map(int,sys.argv[1].split(".")); print(f"{a}.{b}.{c+1}")' "$version")
bad=$(python3 -c 'import sys; a,b,c=map(int,sys.argv[1].split(".")); print(f"{a}.{b}.{c+2}")' "$version")
revision=$(git rev-parse HEAD)
package() {
    local label=$1 image=$2
    docker tag "$image" "localhost:5000/saturday-os:$label"
    docker push "localhost:5000/saturday-os:$label"
    ref=$(docker image inspect "localhost:5000/saturday-os:$label" --format '{{range .RepoDigests}}{{println .}}{{end}}' | grep '^localhost:5000/saturday-os@sha256:' | head -1)
    test -n "$ref"
    python3 deployment/self-host/build_bundle.py "$work/$label.zip" --version "$label" \
        --revision "$revision" --app "$ref" --postgres "$postgres"
}
docker build --build-arg RELEASE_VERSION="$version" --build-arg VCS_REF="$revision" -t sat-package-base:local .
package "$version" sat-package-base:local
# Disposable synthetic feature release: actually change both compiled UI and addon
# source. These images are local rehearsal fixtures, never published.
mkdir "$work/next-source"
git archive HEAD | tar -x -C "$work/next-source"
sed -i 's/Stock finder/Stock lookup/g' "$work/next-source/frontend/src/components/OperationsNav.tsx"
printf '\n# Synthetic incremental addon change for disposable registry measurement.\n' >> "$work/next-source/odoo-addons/saturday_ops/controllers/operations.py"
docker build --build-arg RELEASE_VERSION="$next" --build-arg VCS_REF="$revision" -t sat-package-next:local "$work/next-source"
package "$next" sat-package-next:local
python3 deployment/self-host/ci_registry_delta.py "$version" "$next"
mkdir "$work/failure"
cat > "$work/failure/odoo" <<'SH'
#!/bin/sh
for arg in "$@"; do
    if [ "$arg" = "-u" ]; then
        /usr/bin/odoo-real shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0 <<'PY'
env["ir.config_parameter"].set_param("saturday.ci.failed_upgrade", "committed")
env.cr.commit()
PY
        exit 42
    fi
done
exec /usr/bin/odoo-real "$@"
SH
cat > "$work/failure/Dockerfile" <<'DOCKER'
FROM sat-package-next:local
ARG VERSION
ARG REVISION
USER root
RUN mv /usr/bin/odoo /usr/bin/odoo-real
COPY --chmod=755 odoo /usr/bin/odoo
LABEL org.opencontainers.image.version=$VERSION org.opencontainers.image.revision=$REVISION
ENV SATURDAY_RELEASE_VERSION=$VERSION SATURDAY_RELEASE_REVISION=$REVISION
USER odoo
DOCKER
docker build --build-arg VERSION="$bad" --build-arg REVISION="$revision" -t sat-package-bad:local "$work/failure"
package "$bad" sat-package-bad:local
bash deployment/self-host/rehearsal.sh "$work/$version.zip" "$work/$next.zip" "$work/$bad.zip"
