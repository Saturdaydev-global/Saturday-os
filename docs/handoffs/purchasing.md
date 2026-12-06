# Purchasing and expenses — 2026-12-07

Branch: work/purchasing-expenses. Base: 215b75ee4ee8be1bbd4b9a2b4342336c94a37a0a. See current PR head for implementation commit.

## Implemented
- Configurable native storable raw materials and native on-hand/free stock and completed movement history. Set client-confirmed UoMs and mark materials as Raw material; production consumes these same product variants via native stock moves.
- Native supplier, PO, receipt and vendor bill actions. Raw material PO and bill currency checked at confirmation/posting. Receipt evidence recorded on picking, required for purchase receipts of flagged materials, unique by company/supplier/note and immutable after completion. A backorder needs its own delivery note.
- Configurable company-scoped water/electricity account records (no client seed data), linked to native vendor bills with first-day-of-month billing period, unique account/month and LKR checks. Odoo supplies residual, dates, payment status, payment widget and accounting reconciliation.
- Native vendor payment register records a unique key per wizard/batch; retry of the same wizard/batch fails rather than posting twice. Record cheque reference in native payment memo. A new wizard is a new payment intent; standalone payments and different bill references still need operator verification.
- Saturday React navigation opens focused native Odoo actions; native menu is also available for authorized roles. This is not a complete custom React transaction UI.

## Shared seams
Addon __init__ imports models; manifest adds purchasing security and views; tests/__init__ imports test_purchasing. frontend/src/main.tsx adds purchasing navigation and query-based feature entry. No CI, deployment, lockfile or shared API changes.

## Verification
Read AGENTS, PRODUCT, HANDOFF, ACCEPTANCE, PARALLEL and six RezSat engineering skills. Checked Odoo 19 upstream model/view source for receipt, purchase lines, bill and payment registration. Added native TransactionCase tests for PO receipt and retry, duplicate delivery note, nine synthetic utility accounts, stock-worker access denial, duplicate month and two partial utility payments with reconciliation and duplicate wizard retry.
No local Odoo runtime or browser execution in this connector session; CI result pending at commit creation. Do not mark BUY-01, UTIL-01 or UI-01 accepted until actual test logs and operator journey are verified.

## Remaining
- Check CI and correct failures, verify native supplier bill creation from PO and supplier payments end to end, concurrent duplicate requests, cross-company access, actual cheque/bank configuration and receipt backorder handling.
- Verify operator UX at phone/desktop; replace native transaction screens with simpler React forms only after integration lead agrees on shared durable request-key contract. Native navigation currently shows links even if role cannot open them; Odoo ACLs remain authoritative.
- Configure LKR company, accounting journals and outstanding accounts, client-confirmed UoMs, stock locations and private account identifiers in staging. Confirm receipt evidence and duplicate-note business policy. No automatic payments or offline writes.
