# Purchasing and expenses — 2026-12-07

Branch: work/purchasing-expenses; base 215b75ee. [PR #3](https://github.com/Saturdaydev-global/Saturday-os/pull/3), draft, not merged. Tested implementation head 0d614fff3ac40f12d5b38edc22a840a5ba1c7094; subsequent handoff-only commit does not change application code.

## Implementation
- Native configurable stockable raw material variants (cement, titanium, pigments, dolomite and additional products; client-confirmed units). React displays native qty_available/free_qty for the selected warehouse stock location, paginated and refreshed with role-filtered native actions. Native material list and completed stock movement history are available. Opening quantities use native inventory adjustments.
- Native supplier profiles, POs, receipts and vendor bills. Raw material POs and PO-linked bills use LKR. Receipt evidence is required for flagged purchase materials: supplier delivery note, representative and receiving employee; evidence immutable after completion, note unique per company/supplier. Separate notes are required for distinct receipts/backorders. Raw material PO bill creation locks the native order and rejects a retry with no invoiceable quantity.
- Company-scoped configurable water/electricity accounts; no real account IDs or client seed data. Utility bills are native vendor bills linked to account and first day of billing month, one bill per account/month; native residual, dates, payment status and reconciliation. Correct an existing cancelled/draft bill rather than creating a second bill for the same month.
- Native vendor payment register records a unique key per wizard/batch (wizard ID plus sorted payable line IDs), explicit duplicate precheck and DB uniqueness; same wizard retry is rejected, new wizard is a distinct payment intent. Cheque references use native memo. Configure actual LKR cash/bank/cheque payment method lines and clearing accounts in staging; cash-journal fixture is not a bank clearance test.
- Native transaction forms remain in Odoo Management, including supplier, PO, receipt, bill, payment and utility configuration. The React material page is functional, but not a full bespoke transaction interface. Finance-only roles use the native menu (existing /sat/ shell is stock-user restricted).

## Production coordination
Shared stock authority is native product.product / stock.move and warehouse lot_stock_id. Production consumes those exact variants through native BOM movements; no separate stock calculations or consumption writes. Posted the integration contract and combined receipt-to-manufacturing reconciliation check on [production PR #2](https://github.com/Saturdaydev-global/Saturday-os/pull/2#issuecomment-7462733787). Confirm common units and locations before combined tests.

## Shared seams
Addon root __init__ imports models, models/__init__ imports purchasing; controllers/__init__ imports purchasing; manifest adds security/purchasing.xml, security/purchasing/ir.model.access.csv and views/purchasing.xml; tests/__init__ imports test_purchasing; frontend/src/main.tsx adds purchasing navigation and query-based entry. No CI, deployment, dependency, lockfile or shared API changes. Integration lead resolves shared-file conflicts.

## Verification
Read AGENTS, PRODUCT, HANDOFF, ACCEPTANCE, PARALLEL (including latest main version) and six RezSat engineering skills. Checked Odoo 19 upstream stock, purchase, accounting, payment registration and ORM locking source. No local Odoo runtime or browser execution.

- Run [47686223412](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47686223412), 2788056: installation failed because free_qty is only on product.product; corrected in f3877a6.
- Run [47686426514](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47686426514), f3877a6: frontend, compile, Docker build passed; 0 failed, 1 error of 6 native tests. Receipt and utility permission checks passed; first utility payment reached residual 700; Odoo assertRaises does not accept tuple of exception classes. Corrected with explicit duplicate precheck and single exception assertion.
- Run [47686856685](https://github.com/Saturdaydev-global/Saturday-os/actions/runs/47686856685), 0d614ff: npm test 10/10, npm run build, python -m compileall -q odoo-addons, docker build -t saturday-operations:local . succeeded. Native Odoo command: docker compose run --rm odoo odoo -d saturday -i saturday_ops --without-demo=all --test-tags=/saturday_ops --workers=0 --max-cron-threads=0 --stop-after-init. Logs: 10 post-tests, 0 failed, 0 errors (7 purchasing, 3 existing stock). JS gzip 61.81 kB, CSS gzip 1.18 kB. Artifact upload passed.
- TestPurchasing.test_native_purchase_receipt_and_retry: exactly 100 received and on hand after validation/replay; missing evidence and duplicate note rejected.
- TestPurchasing.test_utility_configuration_permissions: 4 water + 5 electricity synthetic accounts; stock-worker read/write denied; duplicate account rejected.
- TestUtilityPayments.test_native_partial_payments_and_duplicate: 1000 LKR bill, 300 then 200 payments, residual 700 then 500, reconciled native payment records, memo/date and due date checked; duplicate month and same payment wizard rejected.
- TestUtilityPayments.test_supplier_receipt_invoice_and_two_payments: 10 units received, native 1000 LKR PO bill, duplicate invoice attempt rejected, 250 and 300 paid, residual 750 then 450, native reconciliation and partial state.
- TestUtilityPayments.test_utility_company_isolation: foreign-company account access denied.
- TestPurchasingApi.test_material_access_denied and test_material_availability_and_roles: native 80 on hand, 65 available, restricted actions and invalid warehouse rejected; nonstock user denied.

## Remaining release gates
- BUY-01 and UTIL-01 core native cases pass in CI; independent simultaneous committed transaction contention, backorder handling, actual bank/cheque journals and clearance, role-specific native transaction operator journey and UI-01 phone/desktop remain unverified. Standalone payments or distinct wizard intents and manually entered different supplier bill references require operator verification; not a general cross-request idempotency API.
- Confirm raw material names/UoMs, LKR company/cash/bank/cheque accounting setup, receipt-note policy, private utility account import and opening stock in staging. Confirm account manager/user roles and combined receipt-to-manufacturing reconciliation.
- Full simplified React transaction forms are still outstanding if required by operator acceptance. Native forms are a functional interim choice, not a claim of approved UI.
- Review PR against current main and run combined checks. No self-merge, release infrastructure or deployment changes.
