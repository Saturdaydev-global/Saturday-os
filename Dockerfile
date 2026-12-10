FROM node:22.16.0-alpine@sha256:41e4389f3d988d2ed55392df4db1420ad048ae53324a8e2b7c6d19508288107e AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build
FROM odoo:19.0-20261203@sha256:bbd1adfd309c51fe0f37bb5393cd7af7daf4b0618abffefea7809659a33d73a0
COPY --chown=odoo:odoo deployment/self-host/container_start.py /usr/local/bin/saturday-start.py
COPY --chown=odoo:odoo deployment/self-host/extension_policy.py /usr/local/bin/extension_policy.py
COPY --chown=odoo:odoo odoo-addons/saturday_ops /mnt/extra-addons/saturday_ops
COPY --from=frontend --chown=odoo:odoo /build/dist/ /mnt/extra-addons/saturday_ops/static/app/
ARG RELEASE_VERSION=dev
ARG VCS_REF=unknown
LABEL org.opencontainers.image.version=$RELEASE_VERSION org.opencontainers.image.revision=$VCS_REF
ENV SATURDAY_RELEASE_VERSION=$RELEASE_VERSION SATURDAY_RELEASE_REVISION=$VCS_REF
