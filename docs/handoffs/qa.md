# QA handoff — 2026-12-07

Branch work/qa; baseline main bd42b6e5433840b3deb206f4ba125c0c58005e0d. Added real Odoo seed and independent Playwright browser/API suite under tests/qa and tests/e2e. No business logic, shared dependencies or CI files changed. QA fixture establishes 100 on-hand, 25 reserved, 75 free using native quant helpers, not order reservation.

Actual baseline CI: run 47685973547 job 146197451076, 10 Node tests and 3 Odoo tests passed; JS gzip 61.01 kB, CSS 1.18 kB. Production PR #2 b34c8008a8015e59b262227c7ca6736f8813d456 run 47686136642: 10 Node and 6 Odoo tests passed (includes 3 production tests). Employees PR #1 caa273424a2fd5c474b1745704f3929742b3d1b5 run 47686078202: 10 Node and 5 Odoo tests passed (includes 2 employee tests). These are feature-owned tests, not independent acceptance.

P0: purchasing PR #3 at 2788056603b4f1177d8f6bb5d8f32ea18c66662c, run 47686223412 job 146198221718, Odoo registry initialization exited 255: views/purchasing.xml:12, product.template has no free_qty field. Reproduction: clean image and existing CI addon install. Reported on PR #3. Do not merge affected revision.

P1 suspected from source inspection: active Stock Finder has no offline event handling, so the last answer can remain visible after disconnect until refresh/filter change. New offline regression expresses ST-04; runtime reproduction pending.

Local runtime: no Docker or Odoo, github.com DNS failed. New independent suite not executed against Odoo; setup and fixture compatibility remain unverified. Release engineer must wire the documented isolated seed and Playwright commands into CI, pin Python Playwright and browser, and expose results. Existing CI does not discover these files. No full release sign-off. Next: execute new suite on disposable Odoo, capture failures and retest current feature PRs; see tests/qa/README.md for outstanding gates.

## Session close

QA suite commit 6fce6eb7c15d0b429f7f0690e2f2f034bab445b3; draft PR #8. Main advanced to ff792039acbd7ed58cccf5111dbd76888c7726cc (coordination docs only). Existing CI for QA PR was in progress at check; it does not run the new suite. Current release PR #7 has Python Playwright 1.56.0 and Chromium smoke setup; posted coordination comment 7462713244 requesting independent suite execution without weakening assertions. Existing offline issue #6 has QA regression linked (comment 7462712756); frontend PR #4 attempts a fix, not yet independently verified.

Purchasing revised head f3877a638c40041d054d50c085da06ddb399fcae: run 47686426514 job 146198857691 failed on TestUtilityPayments.test_native_partial_payments_and_duplicate at test_purchasing.py:149, TypeError: issubclass() arg 1 must be a class, from passing a tuple to Odoo's assertRaises. Initial XML blocker no longer reproduced; current P1 test execution blocker reported on PR #3 (comment 7462712221). Do not infer duplicate rejection or payment reconciliation passed. Initial blocker comment 7462666879.

Repository metadata returned public visibility, contrary to documentation stating private; integration lead should verify intended setting. No visibility change made. No new independent native/browser tests executed locally. This workstream is available for another session to resume from current PR head; recheck branch head first and do not reset. Next executable step is run QA suite via integrated release CI or a disposable local Docker instance and revise fixtures/locators based on actual failures.

## Lead correction — Dec 7

Lead commit 9c75331e37612817db50a41120848ca07c951708 separates server-path failure from browser offline: refresh regression aborts only stock API requests while navigator stays online and blocks service workers for that test; recovery restores the route. Prior offline case remains intact. Run 47688551608 pending at inspection; legacy CI does not run this Playwright suite. No local Odoo/Docker. Execute all eight cases through release CI, including offline/reconnect and API failure, and capture evidence. PR #8 remains draft; see issue #16.
