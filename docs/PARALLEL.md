# Parallel development — December 11 release

Use RezSat and the private Saturdaydev-global/Saturday-os repository. Main is the integration branch. Five independent feature branches plus one lead. Start from the coordination commit; fetch latest main before reviewing/merging. Do not push feature changes directly to main, force-push, or merge your own PR. Work through real code and native Odoo 19 methods, not mock screens or copied business engines.

| Branch | Owns | Acceptance |
|---|---|---|
| work/production | Manufacturing, consumption, quality release, damage | MFG-01 |
| work/sales-billing | Customer sales, orders, reservation, dispatch/cancel, invoice, print and payments | ST-03, SALE-01/02 |
| work/purchasing-expenses | Suppliers, raw material receipts and payments, utilities | BUY-01, UTIL-01 |
| work/employees | Employee records, attendance, approved wage/advance/payment workflows | HR-01 |
| work/releases | CI/CD, lockfile, Docker/Dokploy, PWA, Tauri signed updates, backups and packaging | REL-01, OPS-01 |
| main (integration lead) | Stock finder, shared shell, API/common contracts, integrated QA and merge | ST-01/02/04, UI-01; all combined gates |

## File ownership and conflicts

Feature agents create distinct frontend/src/features/<workstream>/ files, odoo-addons/saturday_ops/controllers/<workstream>.py and feature-specific models/security/test files where needed. Workstream directory names: production, sales, purchasing, employees. Release agent owns .github/workflows/, Dockerfile, compose.yaml, deployment/, frontend/package.json and lockfile, PWA assets/config and src-tauri (or frontend/src-tauri). No feature agent changes dependencies, CI, or deployment without coordinating with release lead.

Existing shared files (frontend/src/main.tsx, api.ts, style.css, addon manifest, __init__.py and test imports) are integration seams. Keep branch changes there limited to necessary explicit imports, routes, navigation and dependency registrations. Don't rewrite these files. Include exact shared-file edits in PR. Shared security/model imports may be additive; use distinct XML/CSV files and report manifest entries. Integration lead resolves conflicts, never overwrites another feature. Do not build a generalized plugin system just to avoid merge conflicts. Reuse native record rules and no sudo bypasses. For financial/stock writes agree on a durable request-key contract before duplicating any helper; document native idempotency and required integration. Don't implement an independent payment/inventory engine.

Each agent owns docs/handoffs/<workstream>.md (release uses releases.md), reporting commit (or current PR head), implementation, exact tests and outcomes, shared-file edits, blockers and next steps. Do not edit docs/HANDOFF.md, AGENTS.md, PRODUCT.md or ACCEPTANCE.md on feature branches. Lead owns those files on main.

## Review and integration

Open one focused PR to main, preferably with a working end-to-end slice. CI on each PR runs independent tests, build and native Odoo integration tests. New tests must be imported/discovered; verify named test executions and counts in logs. If tools cannot execute locally, use Actions as evidence and report actual results. No fake passes. Draft PRs can record partial work with explicit blockers; do not present as complete.

Lead checks spec, permissions, transaction boundaries, duplicate/retry behavior, native accounting and inventory correctness, regression and browser usability. Merge only reviewed and green current PR heads after updating against main. Re-run full checks on combined main. Shared file conflicts resolved by lead, with feature agents available in separate chats for fixes. No automatic production deploy on arbitrary branch pushes. Only verified immutable release artifacts and approved production deployment; backups and controlled Odoo migrations required.

Priority: Stock Finder plus receipts/production/sales/billing, then attendance, utilities and packaging. Offline financial writes remain deferred until conflict/queue tests pass. Never claim all features are ready because a build is green. Keep client data and secrets out of repo and CI. See AGENTS.md, PRODUCT.md and ACCEPTANCE.md for product and engineering decisions.
