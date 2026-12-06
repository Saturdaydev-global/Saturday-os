# Development handoff — 2026-12-06

Canonical repository: https://github.com/Saturdaydev-global/Saturday-os (private). Use RezSat for GitHub actions. Branch: main. The old saturday-global repository is no longer the target. Source is imported from local commit 83f36cc via the GitHub connector; remote history differs because the local runtime cannot resolve github.com. Use git log -1 --oneline to identify current remote commit.

## Current state

- Odoo 19 and PostgreSQL 16 Docker configuration, small Odoo addon, React/Vite frontend, native authenticated catalogue/attribute/stock APIs and Stock Finder UI. No order creation yet. Native Odoo management link exists; no fake links for unfinished features. Product variants are configurable; no actual client records in source.
- PWA manifest/icons and network-first service worker with offline message. No offline writes, not verified on mobile.
- Stock Finder preserves filters on refresh, retries failed catalogue/attribute loading, uses explicit relational any filters in Odoo 19. Three native HTTP integration tests use synthetic stock fixtures and check permission/filtering; not a concurrent sales workflow.
- Official references previously checked: https://hub.docker.com/_/odoo (dated image tag 19.0-20261203), https://www.odoo.com/documentation/19.0/developer/reference/backend/orm.html (relational any), Odoo 19 test common and stock.quant sources. OCA payroll version compatibility unresolved.

## Verification

- Local cd frontend && npm test — 10 passed, zero failures, Node 22.16.0; rerun 2026-12-06 during import.
- Prior local python -m compileall -q odoo-addons — passed, syntax only.
- Local npm registry DNS failed and Docker executable absent. No frontend production build, npm lockfile, live Odoo HTTP tests, PWA, desktop, benchmark or deployment verification. Check GitHub Actions for current remote CI; never assume green.
- RezSat has admin/push permission on the new organization repository. Initial README commit succeeded. Import uses GitHub tree/commit operations, not force-pushing local history.

## Next executable step

1. Read the latest Actions logs for the import commit. Generate and commit npm lockfile on a network-connected runner, use npm ci, build, initialize Odoo, execute native addon integration tests and a real Stock Finder browser journey. Fix failures before adding modules. Confirm actual native reservation/delivery/cancellation with two concurrent sessions.
2. Implement native manufacturing/receipts as the next thin vertical slice; then sale/order/invoice/payment/print. Keep changes small, test actual operations and update this handoff at each session.
3. See PRODUCT.md and ACCEPTANCE.md for deadlines and gates. No re-planning settled architecture or decorative mockups.

Do not deploy to production or migrate data without validated backups, permissions, configuration and acceptance evidence. Full offline sync and signed Windows updates are unimplemented. Do not call this a finished product.
