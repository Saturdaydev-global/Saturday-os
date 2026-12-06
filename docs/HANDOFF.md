# Development handoff — 2026-12-06

Canonical repository: https://github.com/Saturdaydev-global/Saturday-os (private). Use RezSat for GitHub actions. Branch: main. Parallel workstreams: see [PARALLEL.md](PARALLEL.md). The old saturday-global repository is no longer the target. Source is imported from local commit 83f36cc via the GitHub connector; remote history differs because the local runtime cannot resolve github.com. Use git log -1 --oneline to identify current remote commit.

## Current state

- Odoo 19 and PostgreSQL 16 Docker configuration, small Odoo addon, React/Vite frontend, native authenticated catalogue/attribute/stock APIs and Stock Finder UI. No order creation yet. Native Odoo management link exists; no fake links for unfinished features. Product variants are configurable; no actual client records in source.
- PWA manifest/icons and network-first service worker with offline message. No offline writes, not verified on mobile.
- Stock Finder preserves filters on refresh, retries failed catalogue/attribute loading, uses explicit relational any filters in Odoo 19. Three native HTTP integration tests use synthetic stock fixtures and check permission/filtering; not a concurrent sales workflow.
- Official references previously checked: https://hub.docker.com/_/odoo (dated image tag 19.0-20261203), https://www.odoo.com/documentation/19.0/developer/reference/backend/orm.html (relational any), Odoo 19 test common and stock.quant sources. OCA payroll version compatibility unresolved.

## Verification

- Local cd frontend && npm test — 10 passed, zero failures, Node 22.16.0; rerun 2026-12-06 during import.
- Prior local python -m compileall -q odoo-addons — passed, syntax only.
- GitHub Actions run 47684530806, commit fa28cbf36bd77884e2da7e2ffb628f3ff0d9eee4: job checks succeeded. Logs show 10/10 Node tests, TypeScript/Vite build, Docker image build, Odoo initialization and 3 native HTTP tests (0 failed, 0 errors). Compressed JS 61.01 kB and CSS 1.18 kB. Local Docker/npm DNS remain unavailable. Browser journey, concurrent order reservation, npm lockfile, PWA installation, desktop, resource benchmarks and deployment are not verified.
- RezSat has admin/push permission on the new organization repository. Initial README commit succeeded. Import uses GitHub tree/commit operations, not force-pushing local history.

## Next executable step

1. Parallel workstreams use the original coordination commit and the expanded design/frontend/QA/review contract on main. Follow docs/PARALLEL.md. Integration lead owns main and Stock Finder, reviews PRs and runs combined checks. Dedicated design, frontend and QA workstreams and independent reviewer now share this work as described in PARALLEL.md. Branches may develop concurrently; merge sequentially against latest main.
2. CI run 47685246031 on 215b75e completed successfully; the workflow includes verified frontend and generated npm lockfile artifact upload. Artifact contents have not been separately inspected. Release workstream must commit a verified lockfile, switch to npm ci, package Docker image and implement signed Windows/PWA releases; no secrets in repo.
3. Run a real Stock Finder browser journey and confirm native reservation/delivery/cancellation with concurrent sessions. See PRODUCT.md and ACCEPTANCE.md for release gates. Do not assume CI on newer commits passed.

Do not deploy to production or migrate data without validated backups, permissions, configuration and acceptance evidence. Full offline sync and signed Windows updates are unimplemented. Do not call this a finished product.

## Team update — 2026-12-07

Owner requested dedicated product design/UI UX, frontend engineering, QA and independent code review. The owner's visual references are pending. Main and all five original feature branches were at 215b75e and no open PRs were returned at the coordination check. Do not reset existing work. Design, frontend and QA workstreams use separate branches; reviewer posts findings rather than writing code. The lead retains merge/release authority. No application behavior changed in this coordination update; prior acceptance gaps remain.

## Restart procedure

New chats can start with `Continue Saturday OS.` Read [RESUME.md](RESUME.md), inspect current branch/PR/CI evidence and choose unclaimed work. Existing writers may still be active; use independent review if ownership is unclear. No source or test changes in this documentation update.

## Release backlog and owner-directed dispatch — Dec 7

Created release issues #9–17 for the nine agents and #18 for lead integration. See RELEASE-11.md for assignments, LEAD.md for replacement main-chat instructions. Seven existing PRs preserved; no branch rewrites. Read their actual current heads, comments and logs before integration. Workstream handoffs show partial verified progress, not release acceptance. Design reference recorded but approval pending. Public visibility verified via get_repo; earlier private wording is historical, do not commit private data. No application code or test changes in this coordination commit. Next: owner activates assigned tasks, lead verifies current PRs and resolves shared integration/CI blockers.
