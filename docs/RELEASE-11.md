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


## Dec 7 final-completion session — integration checkpoint

Starting main f454459b20841f7f11552f7b60aa46187482e9dc and CI 47856785133 verified (23 frontend, 38 native, 10 browser/API; Linux/Windows success). #21–23 already merged; #6 closed. Lead used RezSat and relevant agent skills. No production deployment; synthetic data only.

- #24 merged at bce1cc28be40b00ee97a92096f292dfa74524994; exact head fae9161c1c557cac2dc91c071127b157e6f5e28f, CI 47867359124 (23 frontend, 40 native, 10 browser/API; Linux and Windows passed). Daily material movements and native partial receipt/backorder evidence verified.
- #26 receiving: original browser failure before entry; second CI 47870858597 reached both successful partial/backorder receipts on desktop and mobile but movement-history count failed. Fixed duplicate React sibling keys, named report table and added API movement-count/quantity assertions. Exact head 3ff297305d3aae10c6d16f7a77387b0c4d723f0b, CI 47872606472 pending; do not merge until green.
- #30 native utility account/draft bill/posting, purchase bill, vendor voucher payment and history/manager invoice-date report; scoped durable intent and synthetic HTTP regression. Latest head d11d7bec5d02a9430578b6d8d0a72274e1d1e6e8, CI 47872640332 pending; includes #26 code/fix. Not merged. Supplier profile/PO entry and supplier history UI, complete expense/cash-date reports, tracked receipt support where needed and desktop/mobile expense journey remain engineering work.

- #25 merged at f7c67351d0b2326b05b4b3491c7f024cb2a92e20; exact head dcfc10937c8111970c33178f2fad964489a6050f, CI 47868062573 (27 frontend, 38 native, 10 browser/API; Linux and Windows passed). Scoped durable production intent, Web Locks, tab closure/response interruption replay verified in committed factory journey. Full browser-process restart not separately verified.
- #28 head 811c4fbc2827185ff93cda7dd7fdba1b4728dbc3, CI 47870070516: Linux passed 27 frontend, 39 native, 10 browser/API; Windows pending at checkpoint. Manager native lot-specific scrap of unreserved stock at warehouse stock root, durable key and daily production history. Not merged at checkpoint. Material issue/return, broader location handling, full desktop/mobile journey and addon upgrade rehearsal remain engineering tasks.

- #27 merged at 261844824e7083eccfea51f4290f2cac18bb64c7; exact head 5f2f95ab6f2e383261e0995c3410559b4b005050, CI 47869520815 (23 frontend, 39 native, 10 browser/API; Linux and Windows passed). Native linked payment history and local-date order report with current balances.
- #29 head 00fb15c171da44624051a7423aaa2c2ba1a3dc3a, CI 47870629631: Linux passed 23 frontend, 40 native, 10 browser/API; Windows pending at checkpoint. Manager-only full saleable return with original lots and posted credit note; existing payment retained as customer credit. Not merged at checkpoint. Partial/damaged returns, refund/correction workflow, full phone/desktop billing and addon upgrade rehearsal remain engineering tasks; actual client return/payment policy requires owner decision.

Combined main f7c67351d0b2326b05b4b3491c7f024cb2a92e20 CI 47871036710 Linux passed 27 frontend, 40 native, 10 browser/API; Windows canceled by subsequent main push. Latest code main at this checkpoint 261844824e7083eccfea51f4290f2cac18bb64c7; CI 47872502403 started. Check newest exact main CI after each merge, including this documentation update. Do not treat Linux-only PRs as merged or complete. Local Docker/direct GitHub DNS unavailable; GitHub Actions provides native/runtime verification. Remaining client-only inputs: actual utility accounts, suppliers/material units/opening balances, prices/taxes, BOM/curing policies, journals, role assignments and real operator acceptance. Engineering gaps above are not client blockers. #9/#10/#11 remain open; December 7 engineering incomplete, do not advance to December 8 under owner gate. No changes to prior tests weakened.


## Dec 7 final-completion execution — latest checkpoint

This supersedes earlier checkpoints. Code main at checkpoint: `890e390407a140eb8c67980a407aab5920d13fa9` (receiving merge). All six merged PRs passed both required Linux and Windows jobs before merge. Test counts are frontend/native Odoo/independent browser/API; separate committed race/audit/restore checks are not included in those counts.

- [PR #24](https://github.com/Saturdaydev-global/Saturday-os/pull/24) — merged: material movements and native partial receipts (23/40/10); head `fae9161c1c557cac2dc91c071127b157e6f5e28f`; [CI 47867359124](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47867359124).
- [PR #25](https://github.com/Saturdaydev-global/Saturday-os/pull/25) — merged: durable production request/tab closure (27/38/10); head `dcfc10937c8111970c33178f2fad964489a6050f`; [CI 47868062573](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47868062573).
- [PR #26](https://github.com/Saturdaydev-global/Saturday-os/pull/26) — merged: desktop/mobile receipt, backorder, stock/report reconciliation (27/42/11); head `3ff297305d3aae10c6d16f7a77387b0c4d723f0b`; [CI 47872606472](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47872606472).
- [PR #27](https://github.com/Saturdaydev-global/Saturday-os/pull/27) — merged: native linked sales payment history and order-date report (23/39/10); head `5f2f95ab6f2e383261e0995c3410559b4b005050`; [CI 47869520815](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47869520815).
- [PR #28](https://github.com/Saturdaydev-global/Saturday-os/pull/28) — merged: authorized post-release lot scrap and daily production history (27/39/10); head `811c4fbc2827185ff93cda7dd7fdba1b4728dbc3`; [CI 47870070516](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47870070516).
- [PR #29](https://github.com/Saturdaydev-global/Saturday-os/pull/29) — merged: full order correction, native return/credit (23/40/10); head `00fb15c171da44624051a7423aaa2c2ba1a3dc3a`; [CI 47870629631](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47870629631).
- [PR #30](https://github.com/Saturdaydev-global/Saturday-os/pull/30) — open: expenses, utility accounts/bills and vendor payment workflow; prior head d11d7bec5d02a9430578b6d8d0a72274e1d1e6e8 passed both jobs 47872640332 (27/43/11), current merge-resolution head requires fresh verification; head `a34d53057b04649ad913ff039bedd29e44fdabae`; [CI 47876238297](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47876238297).
- [PR #31](https://github.com/Saturdaydev-global/Saturday-os/pull/31) — open: configured native issue/return, corrected TS2774 from run 47874943310; current CI pending; head `fba79ff508cd42454e40dc5d821a12ab71de4668`; [CI 47876059866](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47876059866).
- [PR #32](https://github.com/Saturdaydev-global/Saturday-os/pull/32) — open: supplier creation/edit, purchase orders and history; Linux green (27/46/11), Windows pending; integrate after #30; head `7440210a58bb4110c22aa3c6ff312fb63db16a10`; [CI 47874766412](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47874766412).
- [PR #33](https://github.com/Saturdaydev-global/Saturday-os/pull/33) — open: independent desktop/mobile production and sales operator journey including persistent browser restart; exact CI pending; head `c279d49d23b824ede9698242d1d4a39c36fedbb9`; [CI 47875404327](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47875404327).

Combined main 01aa3d70504c8f616d1b9f9eda8fe30fe49ff4c0 run 47874116112 Linux passed 27/43/10, but later pushes supersede it. Receiving merge 890e390407a140eb8c67980a407aab5920d13fa9 started combined CI 47875964629. Check latest actual main and exact push workflow after this documentation commit and all remaining integrations; do not report canceled/ongoing jobs as pass.

**Gate: December 7 incomplete; December 8 NO-GO.** #9/#10/#11 stay open. Complete candidate CI, resolve dependency merges and rerun combined main. Engineering still includes full desktop/mobile supplier-to-bill/utility/payment journey, daily cash-date expense report and supplier bill filter where required, native partial/damaged return and refund/correction support, full process restart and operator journey verification, tracked/packaged/child-location handling where required, and disposable addon upgrade rehearsal. Do not classify these as client blockers. Full saleable returns use native credit notes; already paid money remains customer credit (no automatic cash refund). Separate staging is a configurable native internal location, not another consumption ledger. Client-only inputs: actual supplier/utility accounts, products, units, opening balances, recipe/BOM and curing/quality policies, prices/taxes, payment journals and return/refund policy, user roles and real operator acceptance. No production deployment. Local Docker/direct GitHub DNS unavailable; use Actions for native verification. No existing tests removed or weakened.


## Final Dec 7 session checkpoint — supersedes pending-head details above

Six verified feature PRs #24–29 are merged (including #26). Code merge head `890e390407a140eb8c67980a407aab5920d13fa9`. Current pre-checkpoint main `3d05c528a26170fdf07d706fa6413bff13601838`; combined CI [47876753034](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47876753034) not yet complete. This docs-only checkpoint starts another exact main run. Do not infer green from earlier results.

- [#30](https://github.com/Saturdaydev-global/Saturday-os/pull/30) — Linux passed 27 frontend/45 native/11 browser-API; Windows running. Head `a34d53057b04649ad913ff039bedd29e44fdabae`; [CI 47876238297](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47876238297).
- [#31](https://github.com/Saturdaydev-global/Saturday-os/pull/31) — Linux passed after TypeScript and Odoo 19 location-field fixes; Windows running. Head `81401d8b7b7e7a7cba7a9d687df3e4dccb6a8207`; [CI 47876971077](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47876971077).
- [#32](https://github.com/Saturdaydev-global/Saturday-os/pull/32) — prior Linux passed 27/46/11; resolved dependency stack requires fresh CI. Head `48dd32ae05297c6b2c32d74e0983867672850816`; [CI 47877825629](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47877825629).
- [#33](https://github.com/Saturdaydev-global/Saturday-os/pull/33) — Linux passed 27/43/10 plus separate full desktop/mobile production/sales and persistent-browser-restart test; Windows running. Head `c279d49d23b824ede9698242d1d4a39c36fedbb9`; [CI 47875404327](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47875404327).
- [#34](https://github.com/Saturdaydev-global/Saturday-os/pull/34) — new supplier filtering, manager-only native payment-date report, refresh fixes, full desktop/mobile supplier/PO/receipt/vendor bill/utility/payment report tests; fresh CI running. Head `93fefa7ea2d8defbee7ac4f5bbccc1194ef817e8`; [CI 47877919828](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47877919828).

PR #30 prior fully green head conflicted with merged receiving; resolved without losing verified receipt code, and new head requires both jobs. #32 and #34 stack is now synchronized with #30 and main. Merge #30 before #32, then #34; verify exact heads and resolve any main changes. #31 and #33 are independent. Full supplier/utility browser tests are implemented, not passed yet. Daily vendor payment-date report is native payment records, not bank settlement. Remaining engineering: partial/damaged returns and refund/other correction workflows, applicable tracked/package/child-location material handling, disposable addon upgrade rehearsal, completed candidate integration and exact final main CI. No real client data or deployment. Actual client configuration and real operator acceptance remain separate. #9/#10/#11 remain open, December 7 incomplete; December 8 no-go.


## Dec 8 (Asia/Colombo) — Dec 7 completion integration

Supersedes earlier pending states. Verified both Linux and unsigned Windows on exact candidate heads before merge; synthetic data only. Prior exact main `ba4b795ab2b5e2d4d792294e0eac9510a19003b1` passed [CI 47896520968](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47896520968) (27 frontend, 46 native, 11 browser/API, independent factory/vendor/sales and persistent browser journeys, backup/restore).

| PR | Exact verified head | CI | Merge |
|---|---|---|---|
| #30 utilities, vendor bill/payment | `a34d53057b04649ad913ff039bedd29e44fdabae` | [47876238297](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47876238297) | `e0a01810560c3b2ce6c4dc6975142fa1591d5be8` |
| #31 material issue/return | `81401d8b7b7e7a7cba7a9d687df3e4dccb6a8207` | [47876971077](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47876971077) | `063e19953946e3a4251ae6151bb15d6e74d211ed` |
| #33 desktop/mobile operator + durable restart | `c279d49d23b824ede9698242d1d4a39c36fedbb9` | [47875404327](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47875404327) | `ba4b795ab2b5e2d4d792294e0eac9510a19003b1` |
| #32 supplier/PO/history | `f9330cbd1684cf715e444ac5fa961c1cf6332e40` | [47896654674](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47896654674) (27/47/11) | `a834bbf62a590372f83bf3c817e5f1f61e0d4d85` |
| #35 partial/damaged return and refund | `19eb6af000dd0750c8b3d69c8876747f3094a174` | [47897386259](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47897386259) (27/47/11) | `469aa18976d722c415439585a98e8e7d07254c8b` |
| #34 full purchasing/utility browser journey + reports | `c89d2a9ff8aa2ee7963c16e087758bb24f85b375` | [47896733357](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47896733357) (27/47/12) | `41db0475bfb6500c81defdf32ef29cdd64975b86` |
| #36 mandatory disposable addon upgrade/replay | `72082d15e81bd3a96eefd0a51af00947bb21c320` | [47897779726](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47897779726) (27/46/11 + old f454459 database upgrade, filestore and request replay) | `ccf8d184d33298e7205d9847d3a2ae2512199d97` |

Remaining exact candidates at this checkpoint:
- #37 `5e986044854f5b014993caaa5373a84232fb7b49`, [47898617272](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47898617272): Linux passed 27/47/11 including native child-location and package damage test; Windows pending.
- #38 `add07c84fddf0004c61ecc09541c7e998fafe62a`, [47899216112](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47899216112): finance-only utility/bill page with stock denial; synthetic 4 water + 5 electricity account coverage; independent desktop/mobile finance journey passed, remaining CI pending.

Fixed supplier-stack documentation conflict and missing synthetic buying-company warehouse. Return/refund requires actual physical return confirmation, explicit credit approval and manager-authorized payment with configured native method; no automatic bank transfer or invented client policy. Ordinary bulk raw receipt/staging supports untracked/unpackaged materials; specialized tracked/package/owner receipt remains native Management if actually required, subject to owner configuration/acceptance. Finished batch damage handles original lots in child/package locations in #37. Actual client data, BOMs, roles, units, tax/pricing, opening balances, payment methods, actual nine account identifiers, operator UAT and physical devices remain private configuration/acceptance gates. No production deployment or release publication. Do not claim final completion until #37/#38 merge on exact green heads and combined main CI passes, including the new mandatory upgrade rehearsal. Issues #9/#10/#11 retain client acceptance gates. Latest pre-documentation main `ccf8d184d33298e7205d9847d3a2ae2512199d97`.

### Subsequent verification

- #37 passed Linux and Windows on exact head `5e986044854f5b014993caaa5373a84232fb7b49` in [47898617272](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47898617272) (27/47/11); merged `5f8e344ee8fe556d67929080978b9451de0308f2`.
- #38 Linux job 146909915080 in [47899216112](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47899216112) completed successfully (27 frontend, 48 native, 12 browser/API). Native nine-account/finance-only permissions regression and full desktop/mobile buying/utility journey executed and passed. Windows job 146909914570 remains running at checkpoint. Merge exact head only after success, then verify combined main, including mandatory upgrade step. No outstanding known failing test at this checkpoint; no claim of final combined acceptance. Main before this documentation update: `5f8e344ee8fe556d67929080978b9451de0308f2`. Issue evidence updated.

### Final feature integration

#38 passed both Linux and Windows on exact head `add07c84fddf0004c61ecc09541c7e998fafe62a` in [47899216112](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47899216112), 27 frontend / 48 native / 12 browser/API. Merged at `3fc38d285b3454898ace36495cd1e817f3381fca`. All feature PRs #24–38 are merged. Development implementation complete for Dec 7 agreed scope; formal gate remains open until final combined main CI passes, and private client acceptance/configuration remains outstanding. No deployment or release publication.

## Dec 8 — lead HR/design integration follow-up

Main `d43b944faea83a24a98a5ae22847ac4c95c20d71` (merged #40–42) passed [48011722190](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/48011722190). Individual #43–46 candidates passed their original checks; [#48](https://github.com/Saturdaydev-global/Saturday-os/pull/48) incorporates their original histories and resolves combined integration. Intermediate [48016624333](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/48016624333) passed 29 frontend, 55 native, three new independent committed HR integrity tests and the existing operational checks, but two new HR browser journeys failed at ambiguous directory status selection. That run is not green. Corrected distinct status labels, exact accessible selectors and attendance offline state handling; added a fourth committed attendance-correction contention test. Full HR desktop/mobile journeys, combined candidate checks and post-merge main checks are required on exact revisions.

Implemented: directory management, audited attendance correction, native employee-row serialization across arrivals/archiving/corrections, durable salary request receipts, grouped native-payment match/reversal, factory-wide salary report and native payment verification. No statutory payroll assumptions or automatic accounting postings. Explicit wage approval remains required. Client wage rules, account mapping and actual operator acceptance remain separate.

Actual main screenshots from artifact 16146875601 and intermediate integrated screenshots from artifact 16147413577 were inspected. Cream, charcoal, olive and terracotta palette, floating pill sidebar, visible control borders and improved disabled contrast are implemented; shared server-authorized navigation, compact mobile menu, direct Stock Finder shortcut and named scrollable regions are in the revised candidate. Stock Finder remains the default. Darker terracotta action shade is a provisional accessible implementation; owner approval of derived styling and optional dashboard/glass direction remains separate. No release publication or production deployment. #47's checkpoint is superseded by this integrated handoff. Do not interpret this checkpoint as approval to release.


## December 9 — engineering checkpoint

Actual December 8 baseline 69e488a passed [48132238392](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/48132238392), including Linux and unsigned Windows. #50 nested offline route fix merged a0a7be7 after green 48133327545; #51 permission-scoped native dashboard merged e02d3a7 after green 48134019702 (30 frontend, 56 native, 17 browser/API tests, 96,137 compressed JS/CSS bytes). Stock Finder remains default; no new dependency or inferred totals. Rendered dashboard at 1280, 768 and 390 pixels inspected from artifact 16201993112. Final combined main CI is not yet verified.

#52 release-hardening candidate includes current QA gates, installer budget, draft publication safeguards, exact restore manifest, failed migration rollback rehearsal, explicit PWA update/reload and actual pinned updater signature-vector tests. Initial run 48135577916 failed malformed manifest regex, fixed in 7c9d148; four isolated manifest cases passed locally. Full revised CI required; no production release, deployment or signing. Repository visibility observed public, unchanged (owner approval required for any change).

December 10 QA (#16): independently execute 26-screen desktop/tablet/mobile checklist, keyboard/contrast/overflow, role and company denial, PWA install/update/restart and pending request recovery, invoice/print/export, transaction races, backup/migration/rollback and performance. Reviewer (#17): review exact SHA/CI, Odoo native integrity, access controls, frontend lifecycle, release gates and dependency/supply-chain integrity; report reproducible findings and rerun corrections. Keep #13/#14/#15/#18 open until engineering checks pass. Technical gap: full screen acceptance, report/export/thermal layouts, PostgreSQL immutable pin, offsite schedule/retention/alerts, concurrent latency, updater end-to-end and production Compose/proxy rehearsal still unverified or incomplete. Separate external gates: authorized staging/hosting, production keys/credentials, real devices/printers, client configuration, operator UAT and explicit launch approval. NO-GO for production; controlled QA may proceed against an exact verified build only.
