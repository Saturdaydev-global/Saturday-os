# QA handoff — 2026-12-07

Branch work/qa; baseline main bd42b6e5433840b3deb206f4ba125c0c58005e0d. Added real Odoo seed and independent Playwright browser/API suite under tests/qa and tests/e2e. No business logic, shared dependencies or CI files changed. QA fixture establishes 100 on-hand, 25 reserved, 75 free using native quant helpers, not order reservation.

Actual baseline CI: run 47685973547 job 146197451076, 10 Node tests and 3 Odoo tests passed; JS gzip 61.01 kB, CSS 1.18 kB. Production PR #2 b34c8008a8015e59b262227c7ca6736f8813d456 run 47686136642: 10 Node and 6 Odoo tests passed (includes 3 production tests). Employees PR #1 caa273424a2fd5c474b1745704f3929742b3d1b5 run 47686078202: 10 Node and 5 Odoo tests passed (includes 2 employee tests). These are feature-owned tests, not independent acceptance.

P0: purchasing PR #3 at 2788056603b4f1177d8f6bb5d8f32ea18c66662c, run 47686223412 job 146198221718, Odoo registry initialization exited 255: views/purchasing.xml:12, product.template has no free_qty field. Reproduction: clean image and existing CI addon install. Reported on PR #3. Do not merge affected revision.

P1 suspected from source inspection: active Stock Finder has no offline event handling, so the last answer can remain visible after disconnect until refresh/filter change. New offline regression expresses ST-04; runtime reproduction pending.

Local runtime: no Docker or Odoo, github.com DNS failed. New independent suite not executed against Odoo; setup and fixture compatibility remain unverified. Release engineer must wire the documented isolated seed and Playwright commands into CI, pin Python Playwright and browser, and expose results. Existing CI does not discover these files. No full release sign-off. Next: execute new suite on disposable Odoo, capture failures and retest current feature PRs; see tests/qa/README.md for outstanding gates.
