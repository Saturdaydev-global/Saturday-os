# Committed-session sales concurrency (ST-03, SALE-02)

Run on the actual Sales-enabled revision or combined main, never on baseline Stock Finder alone. Use the disposable Docker project and password described in README.md. Do not run on customer data. Unlike Odoo HttpCase this starts independent HTTP sessions after the fixture commits in a separate shell process; two threads release a barrier immediately before each request. Record server revision and test revision. Contention is requested concurrently, not proof of exact DB lock overlap; repeat on fresh databases or instrument server transaction overlap if necessary.

```sh
docker compose run --rm -T -e SAT_QA_DISPOSABLE -e SAT_QA_PASSWORD odoo odoo shell -d saturday --no-http < tests/qa/seed_sales.py > /tmp/sat-qa-sales.log
tail -n 1 /tmp/sat-qa-sales.log > /tmp/sat-qa-sales.json
export SAT_QA_SALES_FIXTURE=/tmp/sat-qa-sales.json
python tests/qa/test_sales_concurrency.py
docker compose run --rm -T -e SAT_QA_DISPOSABLE odoo odoo shell -d saturday --no-http < tests/qa/audit_sales.py
```

The fixture requires installed sales and accounting modules and creates two synthetic sales users, LKR accounts, two native variants with ten free units each, and a customer. Run once per fresh database. The test requires exactly one full allocation from distinct competing users; checks native stock before/after cancellation; races same-key bill and payment from two sessions of the winner; reauthenticates and verifies committed results, changed-payload rejection, residual and dispatch. No mocks or skip-on-missing-feature. The test checks inline/downloadable PDF bytes. The separate audit reads actual committed native order, invoice, reversal, payment and stock records through ORM from a new shell; both commands must pass. Browser reload/cross-account intent still requires independent checks. CI should invoke this explicitly on a sales-enabled checkout, not omit failing results or treat baseline as full acceptance.
