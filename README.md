# Saturday OS

Saturday OS is a reusable, lightweight **self-hosted business management application** built with **Odoo Community 19, PostgreSQL 16, React/Vite and Tauri 2**. The same hosted React interface serves browser, installable PWA and a compact Windows desktop client.

**Current package version: 0.1.0 release candidate. No public GitHub release or production deployment has been authorized.** First client release target: December 11, 2026, subject to verification and owner approval.

## Business workflows
- Stock finder: searchable native variants, warehouse and attribute filters, on-hand/reserved/free stock and explicit freshness; lookup does not reserve inventory.
- Production: native manufacturing, material consumption/returns, quality release, damage and daily movements.
- Purchasing: suppliers, purchase orders, deliveries/backorders, vendor bills and payment records.
- Sales: customer orders, reservation/dispatch, native posted invoices, PDF bills, payments and authorized corrections/credit notes.
- Employees: employee directory, attendance, wage/advance/payment workflows and operational reports.
- Utilities: account-level bills, paid/partial balances and reports.
- Native Odoo role/company permissions; **no offline stock or financial writes**.

## Install and distribution
[GitHub Releases](https://github.com/Saturdaydev-global/Saturday-os/releases) is the future distribution channel. The intended image tag is **ghcr.io/saturdaydev-global/saturday-os:0.1.0**, but a deployment must use the verified immutable SHA256 digest provided by the actual release, plus a pinned PostgreSQL digest. Neither digest is claimed as published here.

- **Standard Docker Compose:** download and verify the approved versioned server ZIP, extract it and run `sudo python3 self_host.py install`. The package contains literal application/PostgreSQL digests, automatic private credentials, native persistent volumes, administrator initialization and lifecycle commands. Follow [the distributor index](deployment/self-host/INSTALL.md) and complete HTTPS and backup acceptance before exposure.
- **Dokploy:** use the same package and [Dokploy guide](deployment/self-host/guides/01-DOKPLOY.md) on an already secured VPS; preserve the exact App Name and private state path. No manual secret or database provisioning. Auto Deploy stays disabled.
- **Windows x64:** install the *approved signed* NSIS release. The bundled first-launch screen asks for the customer's HTTPS server URL, checks server identity and compatibility, saves the approved address per Windows user, and uses separate WebView2 profiles per server. Authenticate using the server's own Odoo login. Remote pages have no native Tauri capabilities. Tauri updater signatures are distinct from Microsoft Authenticode code signing.
- **Browser and PWA:** open https://your-server/sat/. Install PWA over HTTPS on supported browsers.

## Architecture
The production installation uses an Odoo container, PostgreSQL, persistent database and filestore volumes, a small native Odoo addon, compiled React assets and a reverse proxy for HTTPS. No Electron, Redis, separate financial ledger or per-customer source fork. Business transaction rules and authorization remain in Odoo.

For disposable localhost development only: copy .env.example to .env, set DB_PASSWORD, then run docker compose build, docker compose up -d --wait db, docker compose run --rm odoo odoo -d saturday -i saturday_ops --without-demo=all --stop-after-init, and docker compose up -d odoo. The root compose.yaml binds Odoo to loopback and **must not be used as the public deployment file**. Frontend checks: cd frontend && npm ci && npm test && npm run build.

[Product specification](docs/PRODUCT.md) · [Acceptance criteria](docs/ACCEPTANCE.md) · [Verification](docs/RELEASE-VERIFICATION.md) · [Candidate notes](docs/RELEASE-NOTES-0.1.0.md) · [Licensing gate](docs/LICENSING.md) · [Handoff](docs/HANDOFF.md).

CI executes Odoo/native and browser tests, synthetic backup/upgrade/rollback verification and Windows packaging. CI alone is **not** a verified physical Windows installation, signed update, customer UAT or authorization for public distribution.
