# December 11 client release — task index

Canonical target: December 11, 2026, Asia/Colombo. Lead directs work; owner activates agents manually. GitHub issues contain the required deliverables and evidence checklist. Do not treat an open PR or old passing CI as completion. Read actual branch/PR head and its logs.

| Agent | Release issue | Branch | Existing PR | Target |
|---|---|---|---|---|
| 1 Production | #9 | work/production | #2 merged | Dec 8 |
| 2 Sales and billing | #10 | work/sales-billing | #5 merged | Dec 9 |
| 3 Purchasing and expenses | #11 | work/purchasing-expenses | #3 merged | Dec 9–10 |
| 4 Employees and salaries | #12 | work/employees | #1 merged | Dec 10 |
| 5 DevOps and releases | #13 | work/releases | #7 merged | Dec 11; CI first |
| 6 Product designer | #14 | work/design | #19 merged (preferences only) | Design direction first |
| 7 Frontend engineer | #15 | work/frontend | #4 merged | Dec 10 |
| 8 Independent QA | #16 | work/qa | #8 merged | Continuous; final Dec 11 |
| 9 Independent reviewer | #17 | Read-only, PR comments | All | Continuous |
| Lead integration | #18 | main / work/integration | #20 merged | Dec 11 |

Known Stock Finder defect #6 belongs to Frontend + QA; lead verifies integration. All checklist issues remain open at creation; lead checks verified evidence and closes them. These are release outcomes, not a claim that existing implementations are complete.

## What the client should receive

A coherent role-aware interface: instant available stock by variant, native production and actual material consumption/damage/quality release, customer sales/reservations/dispatch, one-action LKR billing with printable invoice and payment history, raw material and supplier receipts/payables, four water and five electricity accounts with outstanding balances, employee attendance and approved wage/advance/payment records, practical reports and configuration. Authorized native Odoo Management is acceptable only where the owner explicitly accepts it; no invisible missing workflows. No fabricated customer data, unit prices, recipe, tax, payroll or curing rules.

Same tested React UI across web, installable PWA and signed lightweight Windows distribution; CI, versioned packages, controlled Dokploy/Contabo deployment, backup/restore and approved release. Offline financial writes and independent database synchronization remain excluded until proven. See PRODUCT.md and ACCEPTANCE.md for exact requirements and verification gates.

## Execution sequence

Dec 7: verify current PRs, establish owner-approved visual direction, merge compatible release/QA foundation and shared UI when verified; keep native backend work moving. Dec 8–9: manufacturing, stock and purchasing/sales integration, native billing and payment integrity. Dec 10: employee/utility flows, unified visual pass and full regression. Dec 11: device acceptance, restore drill, verified release artifacts, owner authorization and launch decision. Merge sequence is decided from actual dependencies and evidence, not calendar alone.

## Owner activation

Copy a prompt from the lead. Existing agents retain their branch and PR. A replacement chat can use the same prompt if the old writer has stopped; otherwise use read-only review. Example: `Saturday OS — Agent 2 (Sales). Complete release issue #10; continue PR #5 on its existing branch. Read latest main AGENTS.md and docs/LEAD.md, inspect live PR head, comments, CI and handoff; implement, test, commit, report evidence.` No self-merging. For reviewer, post findings instead of editing feature code. For designer, obtain owner approval rather than inventing it.

## Snapshot (Dec 7)

Eight open PRs (#1–5, #7–8, #19); design handoff and draft PR record owner preferences, not final approval. Earlier branch tests show progress but latest heads and combined behavior are not yet certified. #6 is an open high-severity offline/stale-stock defect; frontend PR #4 attempts a fix. Repository API reports public, contrary to older private references; do not upload secrets/client data. Lead must confirm intended visibility. No production release asserted.

Current integration evidence, unresolved blockers, and exact verification runs: [HANDOFF.md](HANDOFF.md), lead integration checkpoint. Lead updated issues #9–18 on Dec 7. Sales and QA test corrections are committed; their new runs require verification. Release CI is red. No PR merged or release gate closed at this checkpoint.

## Integrated candidate

PR #19 merged into main at 9536f26. PR #20 on work/integration combines the seven remaining workstream heads and lead integration corrections. Latest observed code revision cb50f0f; run 47693779488 pending at checkpoint. See HANDOFF.md for exact evidence. Do not merge individual feature PRs separately while the combined candidate is active. Lead owns integration corrections; QA and reviewer verify #20. No release or deployment approval.

## Merge completion — Dec 7

All eight formerly open PRs (#1–5, #7–8, #20) merged through db89b37; design #19 merged earlier. Zero open PRs at inspection. Linux combined verification green (47781584210, job 146501634988); previous unchanged Windows packaging succeeded (47777900967), exact repeat still running at observation. Main CI follows the merge. No client release or deployment approval; keep release acceptance issues open. See HANDOFF.md for evidence and outstanding gates.

## Dec 7 acceptance follow-up
Main f5ce8deb Verify run 47783722984: Linux checks and unsigned Windows passed. #6 PR #21 adds revoked-session regression; #11 PR #22 wires the existing independent vendor payment probe. #9/#10 committed factory journey and native audit on test/committed-factory-journey. New CI evidence pending; no issue closure or production launch. Remaining client policies and UI/device acceptance are unchanged.

- 2026-12-07 integrated CI run [47822562594](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47822562594), job 146640583352, reached the final distinct production contention test and failed: both 700-unit requests returned 200 with 990 expected raw units remaining. Earlier purchase, manufacturing/release, browser interruption, sales contention, payment, dispatch and PDF assertions reached successfully; final fresh audit did not run. Follow-up locks native products/quants before production, checks aggregate actual material availability in stock UoM, and asserts the 990-unit baseline before racing. Full rerun required; no release acceptance claimed.

## Dec 7 lead integration — follow-up verification
PR #21 head 528a51537a5dd5f8e3e5536157554d9c9b33a0e6 verified Linux/Windows run 47820640525 (23 frontend, 38 native, 10 browser/API; session revocation) and merged at 7fe8aa9442e5f723afd0fa6143bb21d6b7c38006. PR #22 head 37aff6253eaae90d56d74b0c6bfa375c4360ffe3 verified Linux/Windows run 47820839300 (vendor payment contention and replay) and merged at 57e9ffed61fef48b67a165fba5e9f9f4836aa5f4. PR #23 exact production fix d8ba3327de01720872413c15f932e5df437964f9 passed Linux job 146647219931 in run 47824448729: 23 frontend, 38 native, 9 browser/API, committed factory journey, independent sales and employee checks, PDF and restore. Fresh audit: received 2000, consumed 1010+700, raw 290, produced 1000, scrapped 25, released/dispatched 975, second batch 700 held, one vendor bill, one customer invoice, four payments. Native lock contention and exact-key replay regression passed. Combined workflow retains both factory and vendor steps and all evidence logs; exact combined rerun required before merge. Owner UAT, private configuration, actual device/signing and launch gates remain. No deployment.

## Dec 7 lead integration — merged follow-up

All three follow-up PRs are merged: #21 `7fe8aa9442e5f723afd0fa6143bb21d6b7c38006`, #22 `57e9ffed61fef48b67a165fba5e9f9f4836aa5f4`, #23 `82690f7d83f4c814d10ab95f828b9edb079e34cb`. Combined exact PR head `f40f6a2ee1260b580665af1f118835abfe473fd3` passed [Verify 47826993391](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47826993391): Linux 146655774328 (23 frontend, 38 native, 10 independent browser/API tests; committed employee, factory, sales and vendor concurrency; native audits, PDF, Docker and backup/restore), Windows 146655773641 (unsigned 3.16 MiB installer artifact 16063666058). Factory audit: 2,000 received, 1,010+700 consumed, 290 remaining, 1,000 produced, 25 scrapped, 975 dispatched, 700 held; one vendor bill, one customer invoice, four payments. Main push run [47856574888](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47856574888) triggered after merge, initially queued; check latest main run including any documentation successor. #6 closed completed; #9, #10, #11 checked verified subcriteria and remain open with explicit outstanding correction/return, operator browser, reports and client configuration/UAT requirements. No production deployment, signing or real-device acceptance. Continue remaining engineering from main on scoped branches; do not repeat merged work.
