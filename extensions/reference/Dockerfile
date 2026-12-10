ARG CORE_IMAGE
FROM node:22.16.0-alpine@sha256:41e4389f3d988d2ed55392df4db1420ad048ae53324a8e2b7c6d19508288107e AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/src ./core
COPY extensions/reference/frontend/ ./
RUN npx tsc --noEmit && npx vite build --base=/sat_ext_reference/static/app/

FROM $CORE_IMAGE
ARG CORE_IMAGE
COPY --chown=odoo:odoo extensions/reference/sat_ext_reference /mnt/extra-addons/sat_ext_reference
COPY --from=frontend --chown=odoo:odoo /build/dist/ /mnt/extra-addons/sat_ext_reference/static/app/
ARG EXTENSIONS_JSON
LABEL org.saturday.core.image=$CORE_IMAGE org.saturday.extensions=$EXTENSIONS_JSON
