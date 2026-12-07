# Independent QA against real Odoo

Use an isolated disposable Docker Compose project on a machine with Docker and Python Playwright. Never point these commands at staging or production data. The existing compose binds port 8069; ensure no other service is running there. The QA fixture creates synthetic users, variants, companies, quants and an assigned native delivery reservation. The archived variant is an absent combination; native attribute exclusion configuration and sale order reservation are covered separately.

From the repository root, with a random test-only DB_PASSWORD and SAT_QA_PASSWORD exported in the shell (at least 16 characters for the latter):

```sh
export COMPOSE_PROJECT_NAME=saturday-independent-qa
export SAT_QA_DISPOSABLE=1
docker compose build
docker compose up -d db
docker compose run --rm odoo odoo -d saturday -i saturday_ops --without-demo=all --stop-after-init
docker compose run --rm -T -e SAT_QA_DISPOSABLE -e SAT_QA_PASSWORD odoo odoo shell -d saturday --no-http < tests/qa/seed_stock.py > /tmp/saturday-qa-seed.log
tail -n 1 /tmp/saturday-qa-seed.log > /tmp/saturday-qa-fixture.json
export SAT_QA_FIXTURE=/tmp/saturday-qa-fixture.json
docker compose up -d odoo
python -m playwright install chromium
python -m unittest discover -s tests/e2e -p 'test_*.py' -v
```

Wait for the local Odoo login page to respond before executing the test command. Install Python Playwright in an isolated environment; the release engineer owns pinning the dependency and CI setup. Existing Chromium can be selected via SAT_QA_CHROMIUM. The script fails if fixtures or credentials are missing; it does not silently skip tests. The suite does not intercept API calls or replace responses. The in-page offline test requires proactive stale-stock warning, not just a failed refresh. The service-worker navigation test stops and restarts only the explicitly disposable local Compose project; Chromium page-only offline emulation does not reliably disconnect the service worker itself. The script requires the exact project name and local origin above.

Cleanup the disposable project only: `docker compose down -v`. Do not run this command against a project containing client data. Keep fixture JSON, logs, and passwords outside the repository.

## Remaining acceptance coverage

| ID | Required next independent evidence |
| --- | --- |
| ST-03 | Two distinct authenticated sessions race for last stock; native reservations, cancellation and dispatch reconcile. |
| MFG-01 | Independent API calls for 1000 produced, 25 rejected, hold/release and same-key replay; verify real stock and materials, including concurrent retries. |
| SALE-01/02 | Native posted invoice and partial/full payment; duplicate keys, concurrent requests, changed payload, rollback, print/download. |
| BUY-01/UTIL-01 | Native receipt, two partial payments, residuals, duplicate request and permission denial. |
| HR-01 | Advance deduction across two pay periods, retries and unauthorized reads including cross-company. |
| UI-01 | Human nontechnical usability, full keyboard traversal, accessibility audit, feature journeys. |
| REL-01/OPS-01 | HTTPS phone installation, service worker update, Windows signed update/restart, persisted business data, backup restore; measure resource usage on target devices. |

For each defect record severity, exact SHA, reproduction, expected/actual, test command and evidence. A failed or unrun test blocks acceptance; a green unit suite is not a release sign-off.
