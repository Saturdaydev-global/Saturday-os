# Parallel development — December 11 release

Use RezSat and the private Saturdaydev-global/Saturday-os repository. Main is the integration branch. Five existing implementation workstreams, three additional design/frontend/QA branches, an independent reviewer and one integration lead. Read the latest main version of this file even if your feature branch predates it. Start from the coordination commit; fetch latest main before reviewing/merging. Do not push feature changes directly to main, force-push, or merge your own PR. Work through real code and native Odoo 19 methods, not mock screens or copied business engines.

| Branch | Owns | Acceptance |
|---|---|---|
| work/production | Manufacturing, consumption, quality release, damage | MFG-01 |
| work/sales-billing | Customer sales, orders, reservation, dispatch/cancel, invoice, print and payments | ST-03, SALE-01/02 |
| work/purchasing-expenses | Suppliers, raw material receipts and payments, utilities | BUY-01, UTIL-01 |
| work/employees | Employee records, attendance, approved wage/advance/payment workflows | HR-01 |
| work/releases | CI/CD, lockfile, Docker/Dokploy, PWA, Tauri signed updates, backups and packaging | REL-01, OPS-01 |
| work/design | Product UX, owner-approved visual direction, screen and interaction specifications | UI-01 design criteria |
| work/frontend | Shared React shell, reusable UI primitives, visual implementation and cross-feature consistency | UI-01, frontend performance |
| work/qa | Independent browser, integration and regression tests; defect reporting | All applicable acceptance IDs |
| Review (no write branch) | Independent PR review, native Odoo correctness, security, concurrency and scope | All applicable acceptance IDs |
| main (integration lead) | Stock finder, shared API contracts, merge decisions and combined release gates | ST-01/02/04; all combined gates |

## File ownership and conflicts

Feature agents create distinct frontend/src/features/<workstream>/ files, odoo-addons/saturday_ops/controllers/<workstream>.py and feature-specific models/security/test files where needed. Workstream directory names: production, sales, purchasing, employees. Release agent owns .github/workflows/, Dockerfile, compose.yaml, deployment/, frontend/package.json and lockfile, PWA assets/config and src-tauri (or frontend/src-tauri). No feature agent changes dependencies, CI, or deployment without coordinating with release lead.

Existing shared files (frontend/src/main.tsx, api.ts, style.css, addon manifest, __init__.py and test imports) are integration seams. The frontend engineer owns coordinated changes to the shared React shell, UI components and visual styles; the lead retains authority over integration and shared API contracts. Keep branch changes there limited to necessary explicit imports, routes, navigation and dependency registrations. Don't rewrite these files. Include exact shared-file edits in PR. Shared security/model imports may be additive; use distinct XML/CSV files and report manifest entries. Integration lead resolves conflicts, never overwrites another feature. Do not build a generalized plugin system just to avoid merge conflicts. Reuse native record rules and no sudo bypasses. For financial/stock writes agree on a durable request-key contract before duplicating any helper; document native idempotency and required integration. Don't implement an independent payment/inventory engine.

Each implementation agent owns docs/handoffs/<workstream>.md (release uses releases.md; new workstreams use design.md, frontend.md and qa.md), reporting commit (or current PR head), implementation, exact tests and outcomes, shared-file edits, blockers and next steps. Do not edit docs/HANDOFF.md, AGENTS.md, PRODUCT.md or ACCEPTANCE.md on feature branches. Lead owns those files on main.

## Review and integration

Open one focused PR to main, preferably with a working end-to-end slice. CI on each PR runs independent tests, build and native Odoo integration tests. New tests must be imported/discovered; verify named test executions and counts in logs. If tools cannot execute locally, use Actions as evidence and report actual results. No fake passes. Draft PRs can record partial work with explicit blockers; do not present as complete.

The independent reviewer posts actionable findings tied to PR head SHA and file/line references, without changing feature code or merging. Because agents share RezSat, this is independent agent analysis, not independent GitHub identity approval; use PR comments when formal self-approval is unavailable. QA independently records executed tests and failures. Designer checks fidelity to the owner-approved direction; frontend engineer implements cross-feature visual corrections in coordination with feature owners. Lead checks spec, permissions, transaction boundaries, duplicate/retry behavior, native accounting and inventory correctness, regression and browser usability. Merge only reviewed and green current PR heads after updating against main. Re-run full checks on combined main. Shared file conflicts resolved by lead, with feature agents available in separate chats for fixes. No automatic production deploy on arbitrary branch pushes. Only verified immutable release artifacts and approved production deployment; backups and controlled Odoo migrations required.

Priority: Stock Finder plus receipts/production/sales/billing, then attendance, utilities and packaging. Offline financial writes remain deferred until conflict/queue tests pass. Never claim all features are ready because a build is green. Keep client data and secrets out of repo and CI. See AGENTS.md, PRODUCT.md and ACCEPTANCE.md for product and engineering decisions.

## Design, frontend and quality coordination

- Design owns docs/design/ and docs/handoffs/design.md. Ask for the owner's design references and decisions in the design chat, capture approved direction, screen states and interaction rules. Use an editable design file if requested; no generated mockup images by default. Distinguish proposed from approved. Do not change application source or block backend development while waiting for references.
- Frontend owns shared shell, frontend/src/components/ (only components with actual reuse), shared styles and docs/handoffs/frontend.md. Feature engineers continue implementing functional screens in their assigned directories using current patterns. Frontend coordinates targeted changes to those files with feature owners after merge or explicit agreement, not competing rewrites. Use existing React/Vite/plain CSS and native elements unless a justified dependency is approved. Design decisions do not override permissions or native business behavior. No dead navigation or fake data. Integrate owner-approved design as soon as available; use existing restrained styling in the meantime.
- QA owns tests/e2e/ and independent fixtures/test documentation under tests/qa/ and docs/handoffs/qa.md. Coordinate test dependencies, lockfile and workflow changes with release engineer. Feature owners retain their own domain and Odoo integration tests. QA can start on the verified Stock Finder now, then test each PR head and combined main. Use synthetic data, explicit commands, evidence and reproducible defects. Do not weaken checks or fix production code silently.
- Reviewer reads current PR diffs, upstream APIs and test evidence, prioritizes defects by severity and posts comments tied to exact revisions. Do not approve unverified work, modify feature branches, or claim to represent a different GitHub account. Re-review fixes before lead merges.
- No new layer of approval bureaucracy: run design, implementation, QA and review concurrently; only actual release blockers delay integration. The lead merges sequentially, after relevant tests and material findings are resolved. User's design direction is pending; do not invent approval.

## Fresh chats

Follow [RESUME.md](RESUME.md) for role-free task selection, safe claims and recovery. Keep workstream ownership intact. Update handoffs with the next executable action and whether a new writer can take over. Do not assume older sessions have seen these rules until they read main again.

## Owner-directed task dispatch

Release issues and existing PRs are indexed in RELEASE-11.md. The owner activates agents with the lead's exact prompt. LEAD.md governs new requirements, task assignment and merge decisions. Follow the assigned issue before broad role-based recovery; read latest main even on older branches. No duplicate implementations or automatic chat activation.
