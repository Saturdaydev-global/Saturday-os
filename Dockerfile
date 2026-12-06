FROM node:22.16.0-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM odoo:19.0-20261203
ARG RELEASE_VERSION=dev
ARG VCS_REF=unknown
LABEL org.opencontainers.image.version=$RELEASE_VERSION org.opencontainers.image.revision=$VCS_REF
COPY --chown=odoo:odoo odoo-addons/saturday_ops /mnt/extra-addons/saturday_ops
COPY --from=frontend --chown=odoo:odoo /build/dist/ /mnt/extra-addons/saturday_ops/static/app/
