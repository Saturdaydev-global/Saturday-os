# December 10 release verification — incomplete checkpoint

Baseline `f03dde2c67267ff776c0e80c1efbfec6ffe1e535`, [Verify 48341760280](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/48341760280), successful Linux job [148437844422](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/48341760280/job/148437844422). Windows job 148437843708 in progress at observation. Evidence artifact [16302864361](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/48341760280/artifacts/16302864361). Candidate version in frontend/package.json: 0.1.0; not a release authorization. All rows below refer to the baseline, not the corrective branch. Technical evidence is not customer acceptance. No unexecuted criterion is marked passed.

Environment: Ubuntu 24.04 GitHub Actions, native Odoo 19 / PostgreSQL 16 in disposable Docker, built Vite assets, synthetic data and Playwright Chromium; see .github/workflows/verify.yml for exact commands and logs. Native suite: 56 tests; Node: 37; tests/e2e discovery: 20; independent committed HR: 4, factory/production-sales operator and sales race, vendor race passed separately. No local Docker or physical device.

| ID | Baseline behavior and evidence | Status / remaining gate |
|---|---|---|
| ST-01 | Native variants, warehouse and exclusion/filter tests, test_stock.py | Partial: full client catalogue import and operator verification |
| ST-02 | Native on-hand/reserved/free, no search write, quantity boundary browser tests | Partial: invalid quantity feedback correction pending CI |
| ST-03 | Committed sales race, cancellation and dispatch; native factory audit | Technical evidence passed; independent review/client configuration pending |
| ST-04 | Role/company denial, expiry, session revocation, offline/reconnect; stock tests | Partial: actual server outage extension and gateway fix pending CI |
| MFG-01 | Factory audit 1000/25/975, material 2000 received, 1010+700 consumed, 290 remain, 700 held | Partial: complete single-day journey and field BOM/hold settings |
| BUY-01 | Native receipt, backorder, evidence, supplier bill/payments and committed vendor contention | Partial: unified factory day, client cheque/account policy |
| SALE-01 | Native LKR posted bill, PDF, partial/full payments and desktop/mobile operator journey | Partial: configured tax, thermal/A4 hardware and complete return journey |
| SALE-02 | Native races, request replay, rollback and sales tests | Partial: end-to-end integrated return/correction, full independent review |
| HR-01 | Native HR tests, four committed contention cases, desktop/mobile HR and attendance restart | Partial: same-day factory journey, private wage/OT/account policy |
| UTIL-01 | Native synthetic nine accounts, partial payments, finance role, buying journey | Partial: single-day journey, private utility IDs and policy |
| UI-01 | Desktop/mobile operator journeys, stock keyboard/reflow and dashboard/raw stock tests | Partial: full 26-screen actual screenshots, accessibility review and human UAT; derived design approval pending |
| REL-01 | PWA update/manifest/offline tests, unsigned Windows pending at observation | Partial: gateway correction, Windows final outcome, actual signed updater/install and physical device performance |
| OPS-01 | Native DB/filestore restore, backup retention/mirror, upgrade and rollback passed | Partial: actual authorized hosting/proxy/credentials/offsite alerts and restore validation |

## Findings

- Medium: frontend/public/sw.js lines 6–9 on baseline, a reachable proxy returning 502/503/504 yields generic gateway response rather than the explicit recovery UI. Local VM regression reproduced (502 != 503); treat only those gateway statuses as unavailable, preserve other responses including permission denial and never intercept writes/API. Two local regression cases pass; CI and real browser outage assertion pending.
- Medium: frontend/src/main.tsx StockFinder input and tests/e2e/test_stock.py lines 175–196, enter zero, negative or fractional quantity. Existing test only checks absence of a stock promise; no validation explanation or accessible invalid marker. Add inline associated error, preserve optional blank; extend browser test. Static source evidence; browser reproduction and correction verification pending.
- Release coverage gap: tests/qa/test_factory_journey.py lines 100–end and tests/qa/audit_factory.py verify committed buying/production/sales, not one full 20-step HR/utility/returns day. Separate tests are useful but not substitutes. Expand fixture and fresh native audit, run with real Odoo.
- Public repository verified; owner must decide distribution privacy. No sensitive data, credentials or production changes made. Separate reviewer identity unavailable in this session.

## Launch checklist (blocked)

Use deployment/README.md for exact deployment commands and isolated recovery procedures. Verify corrective branch Linux/Windows and review diff, merge only green current head, re-run combined main, inspect screenshots and finish full factory-day test/review. Record exact SHA, immutable image digest and versioned artifact checksums. Confirm private product catalogue, units, BOM/quality, opening balances, LKR tax/journals, roles, utility IDs and wage/advance/cheque policies. Configure protected release environment, HTTPS origin, secrets, restricted DB, offsite backup/retention/alerts and isolated restore; rehearse exact version upgrade/rollback. Obtain owner design approval, real nontechnical operator UAT, staff training on stock search vs reservation, production hold/release, receipts, invoice/payment/dispatch, returns, salary and utility workflows; test actual phone/PWA, Windows install/signed update and printers. Approve launch explicitly before any production distribution or deployment. No production release in this session.


## Follow-up evidence

PR #55 passed Linux and Windows in run 48344444511 and merged at `60592132f98e1860e410c686a9d5b2164c1cdff3`. PR #56 first run 48346615846 failed in the test RPC adapter after the native return and utility scenarios; explicit void response handling and native readback added. Full factory-day audit and combined main remain pending on this branch.


## Dec 10 reusable distribution follow-up

Baseline main e3bcb987056d0bb702b5867772fe5ed6cdb2ef3a, Verify run 48545196627 completed success. No GitHub Releases found at audit. Draft PR #57 replaces a per-customer SAT_APP_URL with bundled local first-launch verification, separate verified-server WebView profiles and a public read-only Odoo identity endpoint; adds a one-time protected installer, Dokploy guide and release bundle files. Candidate CI and physical Windows testing remain required; do not mark REL-01 or OPS-01 complete. Two early packaging PR runs (48548837351, 48549159856) were invalid workflow syntax, corrected in 775933d9b85e8b45a9dca1e007be7dc6514f520f. Owner-controlled release environment secrets and license audit still outstanding.
