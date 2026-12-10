# Product and release contract

Saturday OS is a reusable, low-resource operations application for small businesses. The first deployment is an interlock paving-stone manufacturer. The owner must answer stock inquiries without counting the yard. Deliver working online workflows by 11 December 2026; do not hide incomplete features behind mock data.

## Initial factory workflows

| Area | Minimum usable workflow |
|---|---|
| Catalogue and stock | Odoo product families and variants with Size (4×4, 4×8), Colour (white, black, red, orange, yellow) and Type. Filter attributes, show on-hand, reserved and available quantities for saleable locations, show checked time; search is not a reservation. Elysian is red/black/white only. |
| Production | Record date, product variant, produced pieces, rejected/damaged pieces and responsible staff. Native manufacturing/stock moves, actual raw material consumption, quality release if needed. Do not make curing stock available. |
| Sales and bills | New sale with customer (name, phone optional as policy allows), variant dropdowns, quantity and price, total LKR, discount if allowed, payment method and amount. Native order, reservation, invoice and payment. Print/download a posted bill, not an editable fake invoice. Distinguish invoice, fulfillment and payment. |
| Raw materials | Cement Type 1/2, titanium, pigments, dolomite. Units confirmed by client. Opening balance, receipts, consumption, closing balance; native purchases and inventory. |
| Suppliers | Supplier, invoice/delivery note, purchase date, material/variant, quantity, unit, unit price and amount. Record supplier representative and receiving employee; payments independently support cheque number/date, receiver name/NIC/signature only where needed. Protect PII. |
| Employees | Employee record, arrival/departure, daily attendance; daily wage, overtime, salary total, advances, actual payment and remaining amount. Verify OCA payroll compatibility and local pay rules before computing payroll. |
| Utility bills | Four water and five electricity account records (actual IDs imported privately); billing month, amount, due date, payment date/amount, outstanding balance and paid/partial/unpaid. Use native accounting records. No automatic utility payments. |
| Reports | Simple daily stock/production/sales/material and payroll/bill tables, print/export when needed. No charts by default. |

## UI
One restrained, responsive React interface. White/neutral surfaces, one accent, readable type, ordinary forms and tables, clear text buttons, minimal labels. Put stock finder first. Billing: customer, item selection, quantity, price and total, one main action; show invoice preview after generation, not a duplicate invoice alongside an already busy form. Hide administrative complexity from operators; Odoo admin remains available to authorized managers. No branding or photos required for the first client's UI. Use LKR, not INR or RM. Sample data is never production data.

## Architecture and distribution
- Odoo Community 19 + PostgreSQL 16, small Odoo addon serving same-origin APIs and compiled React/Vite assets. Docker Compose, Dokploy on Contabo or local LAN server. Verify the dated Odoo image tag and OCA compatibility in CI. Avoid extra services.
- Native Odoo sessions for web/PWA. Windows uses the same built frontend in Tauri, not a second UI. Desktop authentication/session, server configuration, secure origin/IPC and update behavior must be tested before release. Do not embed an admin credential or expose arbitrary privileged commands to remote pages.
- PWA installation over HTTPS; service worker updates assets without losing data. Current offline page only; future browser IndexedDB/local desktop storage as needed. Hosted or local Odoo+PostgreSQL authority; a standalone offline desktop package and hybrid write sync are separate release gates.
- GitHub Actions: check, build, version, release; deploy web/PWA to configured server, signed desktop updater with controlled rollout. Protect release/signing keys; do not publish private GitHub tokens in a client. Backend updates are not interchangeable with static UI updates. Never automatically apply unreviewed DB migrations to all clients.
- Configurable modules, roles, branding, business settings. One shared repo, independent customer DBs. No client-specific fork. Repository contains only generic configuration and synthetic records.

## Decisions still requiring field confirmation
Shine vs Matt Titanium and exact type/finish combinations (do not hardcode guesses); whether Elysian is a separate family/shape; sizes/units; curing and inspection; unit prices, discounts, delivery and taxes; material units and recipes; daily wage/overtime/break/advance policy and statutory requirements; cheque/signature workflow; roles; internet reliability; private opening stock and utility account import.

## Release gates (five days, not a guarantee)
- Dec 7: deploy staging backend, native stock finder verified, real attribute filtering and inventory permissions.
- Dec 8: manufacturing, damage, raw material stock/receipts and reconciliation.
- Dec 9: sales, native bills, print/PDF, payments and suppliers.
- Dec 10: employees, attendance, approved pay/advance workflow and utilities.
- Dec 11: client acceptance, PWA, Windows packaging/updater, release pipeline, backups/restore and deployment. Block live use if critical integrity checks fail.

Performance targets (unmeasured): compressed initial UI <500 KB, Windows installer <15 MB excluding WebView2, full desktop process tree idle <150 MB RAM, idle CPU <1%, startup <2 s, typical API <300 ms under defined test load. Start with 2–4 vCPU / 4 GB RAM server for small staging load; measure Odoo and PostgreSQL before capacity claims. No frequent polling, whole-database downloads, large chart or animation libraries. Paginate and load only relevant records.

## Owner-approved installation contract — December 10
Saturday OS must install without source familiarity. Generic Windows first-launch “Connect to your workspace” with customer HTTPS URL is approved; retain server identity checks and isolated sessions.
- Generate strong independent PostgreSQL and Odoo master credentials and protected Odoo config automatically on first install; persist securely across restarts/upgrades and fail closed on missing/inconsistent existing secrets. No mandatory ODOO_CONFIG_PATH, manual digest entry, database or storage provisioning. Automatically create persistent DB and filestore volumes; initialize saturday_ops only on a proven fresh database. No default admin exposed publicly; secure first-admin configuration must not overwrite existing credentials or data.
- The versioned release contains deployment-ready Compose with literal exact verified Saturday OS and PostgreSQL image references, checksum/provenance and tested scripts for install, admin, health, backup configuration, upgrades, rollback and recovery. Normal startup never silently migrates or reinitializes an existing database. Explicit maintenance operations must preserve project/volume identity and refuse destructive or ambiguous state.
- Support Ubuntu 24.04 / Contabo or equivalent / Docker / Dokploy HTTPS on already bootstrapped VPS and standalone Compose. Reuse existing VPS security/Dokploy bootstrap, backup and native Odoo functionality; no extra infrastructure services unless justified.
- Bundle step-by-step guides for Dokploy, standalone Compose, Windows connection, PWA, first business configuration, backup/disaster recovery, server/desktop updates, rollback and troubleshooting. Prove actual generated package on disposable infrastructure, including repeated install, restart, upgrade and recovery. #13/#16/#17/#18; P0 release gate. Production signing, hosting, physical device acceptance and explicit launch authorization remain separate.
