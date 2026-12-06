# Saturday OS

Lightweight business operations software built on Odoo Community 19 and PostgreSQL 16. One custom React/Vite frontend for browser, PWA and future Windows packaging. Initial factory release target: 11 December 2026.

## Current slice

Authenticated stock finder with native Odoo inventory permissions; product family, warehouse and dynamic attribute filters; on-hand, reserved and available stock; quantity availability check (not a reservation); pagination and refresh. Responsive frontend, PWA manifest and offline warning, no offline write support. Native Odoo handles the authoritative data. No mock fallback, second ledger or extra server.

## Local staging (Docker required)

1. Copy .env.example to .env and set a unique strong DB_PASSWORD. Never commit secrets.
2. Run `docker compose build`.
3. Run `docker compose up -d db`.
4. Run `docker compose run --rm odoo odoo -d saturday -i saturday_ops --without-demo=all --stop-after-init`.
5. Run `docker compose up -d odoo`.
6. Visit http://localhost:8069/odoo, sign in and immediately change default admin credentials. Create individual internal users with relevant Inventory permissions. Bootstrap only on a trusted local machine. If initialization requires explicit database creation, run `docker compose exec db createdb -U odoo saturday` and retry initialization.
7. Set company currency to LKR before transactions. Configure warehouse and a tracked Goods product template with native Size, Colour and Type attributes. Confirm valid combinations with the client (Elysian is red/black/white only). Keep curing, rejected and quarantined stock outside the saleable stock location subtree. Record opening stock with Odoo inventory adjustments; assign SKUs and units. Use synthetic quantities first.
8. Visit http://localhost:8069/sat/ and check against native Odoo stock. Mobile PWA installation requires HTTPS.

Compose is staging-only and binds loopback. Remote staging can use SSH port forwarding. Production Dokploy requires TLS, private service network, Odoo proxy mode, restricted database management, rotated credentials and PostgreSQL plus filestore backups. Verify restore before deployment. Pin image digests and commit npm lockfile when available. Do not upgrade Odoo major versions just by swapping images.

## Verification

`cd frontend && npm test` runs independent logic tests (10 passed locally). `python -m compileall -q odoo-addons` checks Python syntax. GitHub Actions includes frontend build and native Odoo HTTP tests. Check the actual run: no live integration/build/deploy result is claimed at import. Local Docker unavailable, npm registry DNS failed. Lockfile not generated.

## Continue development

Read [AGENTS.md](AGENTS.md), [product contract](docs/PRODUCT.md), [acceptance tests](docs/ACCEPTANCE.md) and [handoff](docs/HANDOFF.md) before changing code. Use RezSat for all GitHub operations. Repository: https://github.com/Saturdaydev-global/Saturday-os.

Next: verify the live Stock Finder, then build native manufacturing/receipts, sales and bills, employees and utilities, PWA/Windows packaging and release checks. No full offline sync, payroll integration, desktop updater or production deployment yet. Never commit client records or credentials. Review upstream licensing before distributing packaged software.
