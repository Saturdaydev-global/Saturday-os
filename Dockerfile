FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM odoo:19.0-20261203
COPY --chown=odoo:odoo odoo-addons/saturday_ops /mnt/extra-addons/saturday_ops
COPY --from=frontend --chown=odoo:odoo /build/dist/ /mnt/extra-addons/saturday_ops/static/app/
