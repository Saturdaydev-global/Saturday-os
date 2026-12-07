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

## Lead integration checkpoint — Dec 7

Observed starting main 4c4f2d547036b467e251d5e11ed121ed0be79e7d, Verify run 47687360140 success. Canonical repo visibility public (do not upload private data). RezSat used for all operations. Eight open PRs after new design PR #19; no PR merged or deployment performed.

| PR | Observed code head | Actions evidence | Integration blocker |
|---|---|---|---|
| #1 Employees | 7a1d45c | 47686609802 success | Selector/timezone fixes accepted in source; targeted regressions, independent allocations, correction/reversal and native accounting reconciliation pending. |
| #2 Production | 0a7caaf | 47686905551 success | 1000/25/975 feature test passed; batch-specific quality isolation under same-variant shortage, metadata guard re-review and independent committed transactions pending. |
| #3 Purchasing | 8850b88 | 47687187541 success | Payment intent does not survive new wizard, standalone LKR vendor bill guard, independent concurrency and custom transaction UI/owner acceptance. |
| #4 Frontend | 936f8fb | 47686595300 success | Browser offline handled; server-path outage while online, bounded freshness and browser acceptance still open (#6). |
| #5 Sales | dbbc7f4 | 47688548577 pending at inspection | Earlier 47686968708 failed two new-customer tests; lead corrected native LKR fixture fallback, production guard unchanged. Durable reload intent, ORM key protection, contention and PDF pending. |
| #7 Releases | a989222 | 47687297261 failed | Linux browser Product locator timeout (job 146201693257); Windows gtk-sys dependency conflict via dialog/rfd (job 146201693647). Restore and signed release skipped; Cargo.lock/independent QA wiring required. |
| #8 QA | 9c75331 | 47688551608 pending at inspection | Lead separated server-path outage from browser offline test; legacy CI does not execute new independent Playwright suite. |
| #19 Design | 476fe8a | 47687959673 success | Documentation only; owner-approved dashboard-first direction not finalized, current product contract still Stock Finder-first. |

Sales code-head correction dbbc7f44f812555de130be6e4b29ccad0b50deb1: Odoo 19 upstream product.pricelist fallback searches active unrestricted pricelists before config parameter. Set synthetic LKR fixture sequence and assert selected fallback; do not loosen currency/rollback checks. QA code-head correction 9c75331e37612817db50a41120848ca07c951708: route abort for stock endpoint with browser online, separate offline case unchanged. Local git DNS failed; no Docker/Cargo. These are committed test changes, not verified runtime fixes. Re-fetch heads after handoff-only commits. Updated existing issues #9–18 with exact blockers and next acceptance requirements, not closed. PR #7 and #8 returned non-mergeable at initial check; diagnose current base/conflicts before integrating. Draft PRs and green isolated checks are not release approval.

Next executable order: DevOps #13 fix failed jobs and wire independent QA #16, then fix high-risk native production #9, sales #10 and purchasing #11 findings; frontend #15 closes #6 with QA; employees #12 resolves remaining policy/transaction tests; designer #14 finalizes owner decisions. Independent reviewer #17 and QA #16 reverify actual heads and report evidence; lead #18 integrates sequentially, reconciling shared shell, addon imports/manifest and security without overwriting work, runs combined main verification. Do not merge unreviewed or failing code, mark unrun tests passed, or deploy.

## Integrated candidate — Dec 7, second lead session

Merged documentation-only design PR #19 (head 0c065e1654f7976c55dd43afb5f737bba4a4a253; CI 47691924262 10 frontend/3 native passed against 631727e). Merge commit 9536f2623598f071cb587c6092d8db1af75c23dd; main run 47693255245 passed. Owner-approved source palette recorded, detailed design/route decision and UI implementation still open.

Combined integration draft PR #20, branch work/integration. Commit 3cea3fa41eebb4da2437b26ac1c83623d8863975 preserves all seven remaining workstream heads as parents alongside main: #1 d1eedcc, #2 9cb9f0c, #3 f52c0a0, #4 483cb9f, #5 bc5a2fe, #7 0a5184e, #8 af04edd. All 85 changed paths accounted for; six conflicting shared paths reconciled (frontend main, addon manifest, root/models/controllers/tests imports). Follow-up cb50f0f8122f277ba75643ba1fd96ced1aadfe6d adds regression and CI wiring. No force-push, no feature PR closed, no deployment. Existing agents should not merge or overwrite this candidate.

Isolated evidence: production 47690611422 passed 10 frontend/11 native; purchasing 47690640265 passed 10/12; sales 47690628658 passed 17/9; frontend 47690409994 passed 16/3; QA 47692475484 passed legacy checks (no independent browser); employee run 47690780321 still in progress at observation; releases 47690124832 failed Windows serde_json and browser/QA seed. Synthetic restore passed in that run. Reviewer confirmed previous fixes but found lot-tracking sales incompatibility, payroll void defaults and vendor metadata persisted defaults; candidate addresses these in source. Native lot sales keeps saleable location/stock locks, rejects serial-tracked goods, verifies actual lot assignments and adds two released lots plus held stock, cancellation and dispatch regression. Explicit protected defaults added with tests. Windows direct serde_json and matching already-resolved dependency lock entry; same-origin PDF navigation and native return-to-sales menu, arbitrary new windows still denied. Actual Windows print/update not proven.

Combined run 47693600372 on 3cea3fa passed npm ci/test/build, version/lock/bundle checks, Python compile and image build; cancelled during native integration and Windows build by successor. Current run 47693779488 on cb50f0f pending at observation. This adds independent stock browser reconnect/expiry and committed sales session race + PDF + native readback. Do not interpret any new regression as passed until logs prove it. Local github.com DNS fails; Docker/Cargo absent, no local runtime verification. Candidate is GitHub-mergeable but draft pending exact combined results and review.

Next executable step: lead re-fetch #20 head/current run, inspect failed job logs, fix on work/integration only, keep CI checks and assertions intact. Independent reviewer #17 and QA #16 review the combined head, explicitly verify native Odoo registration, lot dispatch, protected defaults, independent stock and sales checks, payments/HR reconciliation, backup and Windows build. No merge to main until verified, then merge #20 preserving ancestry (original PRs should be marked merged; verify actual GitHub status). Keep acceptance issues open for remaining committed purchasing/production concurrency, complete end-to-end material→production→sale, full UI/role acceptance, field configuration, signed Windows/device tests and owner launch approval. No private client data in public repository.

## Integration timeout correction — Dec 7, 13:31+05:30 session

All eight open PRs unchanged at session start; main fa8c2912aadab5a94b2b6e2a50ca6e5c68c74cdc, run 47693902707 success. Combined PR #20 cb50f0f run 47693779488: 23 frontend tests, locked build, compile and Docker build passed; Windows job 146222088999 built/uploaded unsigned 3.16 MiB NSIS test installer (artifact 16006707446, placeholder example.invalid configuration; not client-ready). Linux job 146222088800 cancelled at TestEmployeeAllocations.test_independent_committed_allocations after ~33 minutes without progress; original employee PR #1 run 47690780321 job 146212624356 stalled at the identical test for nearly six hours and was cancelled. No remaining native/browser/committed sales checks ran in the combined job. Upstream Odoo 19 registry creation holds the module-loading lock; spawning committed registry users inside post-install tests is an unsafe harness context. Lead moved the unchanged allocation/race/readback assertions to tests/qa/employee_allocations.py, executed in a fresh shell after installation as a required CI step; added lock/statement and hard process timeouts, disposable database guard, explicit success marker and log artifact. Commit a714a3d9f2461d12dade6857704bdcca0fc231a3 on work/integration. This is a source-backed diagnosis/correction, not a confirmed test pass. New run 47776944825 started; review all current-head job logs, including the relocated employee test and native suite, browser, sales race/PDF, restore and Windows. Merge #20 with ancestry only after verified checks and review; original seven heads are already ancestors, no separate conflicting merges. No production deployment. Local Docker/Cargo and github.com DNS unavailable as reconfirmed. No new independent reviewer comments on #20 at inspection.

## Native suite first completed combined execution — Dec 7

Run 47776944825 job 146486362205 on a714a3d completed native suite: 0 failures, 1 error of 38 tests. The repeated employee allocation installation hang is no longer present; relocated independent shell check was skipped because the native suite failed. Only reported test error: TestEmployeePaymentMatch.test_native_payment_match_and_reversal, test line 53, AccessError accounting read access required. Odoo 19 addons/account/security/account_security.xml explicitly shows Community account.group_account_manager implies account.group_account_invoice, not account.group_account_readonly. Lead commit e82c527486e83e7a055b737346ed3b079a0ac12f grants the synthetic authorized verifier the required explicit readonly group; no production permission relaxation; HR-only denial remains. Current-head rerun required. Lead coordinates #20; employee agent #12 may investigate further payroll-specific failures on a scoped fix, DevOps #13 owns CI diagnostics, QA #16 and reviewer #17 verify combined candidate. No PR merged in this session; separate release acceptance gates remain open.
