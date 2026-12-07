"""Read committed factory movements and native accounting in a fresh Odoo shell."""
import os

if os.environ.get("SAT_QA_DISPOSABLE") != "1" or env.cr.dbname != "saturday":
    raise RuntimeError("Disposable QA database required")
company = env["res.company"].search([("name", "=", "QA Integrated Factory")])
assert len(company) == 1
env = env(context=dict(env.context, allowed_company_ids=[company.id]))
supplier = env["res.partner"].search([("name", "=", "QA Factory Supplier")])
customer = env["res.partner"].search([("name", "=", "QA Factory Customer")])
raw = env["product.product"].search([("name", "=", "QA Factory Cement")])
finished = env["product.product"].search([("name", "=", "QA Factory Paver")])
assert len(supplier) == len(customer) == len(raw) == len(finished) == 1
purchase = env["purchase.order"].search([("partner_id", "=", supplier.id)])
assert len(purchase) == 1 and len(purchase.picking_ids) == 1
receipt = purchase.picking_ids
assert receipt.state == "done" and receipt.sat_delivery_note == "QA-FACTORY-RECEIPT"
assert receipt.sat_receiving_employee_id and receipt.sat_supplier_representative
assert purchase.order_line.qty_received == 2000 and receipt.move_ids.quantity == 2000
vendor_bill = purchase.invoice_ids
assert len(vendor_bill) == 1 and vendor_bill.state == "posted"
assert (vendor_bill.amount_total, vendor_bill.amount_residual) == (4000, 2500)
vendor_payments = vendor_bill._get_reconciled_payments()
assert len(vendor_payments) == 2 and sorted(vendor_payments.mapped("amount")) == [500, 1000]
assert set(vendor_payments.mapped("sat_vendor_intent_ref")) == {"QA-FACTORY-V1", "QA-FACTORY-V2"}
assert env["account.payment"].search_count([("partner_id", "=", supplier.id)]) == 2
batches = env["mrp.production"].search([("product_id", "=", finished.id)])
assert len(batches) == 2 and all(m.state == "done" for m in batches)
batch = batches.filtered("sat_release_at")
held = batches - batch
assert len(batch) == len(held) == 1
assert (held.product_qty, held.sat_rejected, held.sat_damaged) == (700, 0, 0)
assert held.move_raw_ids.product_id == raw and all(m.state == "done" for m in held.move_raw_ids)
assert sum(held.move_raw_ids.mapped("quantity")) == 700
assert (batch.product_qty, batch.sat_rejected, batch.sat_damaged) == (1000, 25, 0)
assert batch.move_raw_ids.product_id == raw
assert all(m.state == "done" for m in batch.move_raw_ids)
assert sum(batch.move_raw_ids.mapped("quantity")) == 1010
lot = batch.sat_batch_lot_id
assert lot and env["stock.lot"].search_count([("product_id", "=", finished.id)]) == 2
assert batch.lot_producing_ids == lot
scrap = env["stock.scrap"].search([("origin", "=", batch.name), ("state", "=", "done")])
assert len(scrap) == 1 and scrap.scrap_qty == 25 and scrap.lot_id == lot
release = batch.sat_release_move_id
assert release.state == "done" and release.quantity == 975 and release.move_line_ids.lot_id == lot
warehouse = batch.sat_warehouse_id
assert raw.with_context(location=warehouse.lot_stock_id.id).qty_available == 290
assert finished.with_context(location=warehouse.sat_production_hold_id.id).qty_available == 700
assert held.sat_batch_lot_id and held.sat_batch_lot_id != lot
assert not held.sat_release_move_id
orders = env["sale.order"].search([("partner_id", "=", customer.id)])
assert len(orders) == 1 and orders.order_line.product_uom_qty == 975
delivery = orders.picking_ids
assert len(delivery) == 1 and delivery.state == "done"
assert delivery.move_ids.quantity == 975 and delivery.move_ids.move_line_ids.lot_id == lot
invoice = orders.invoice_ids
assert len(invoice) == 1 and invoice.state == "posted" and invoice.currency_id.name == "LKR"
assert invoice.amount_total == 97500 and invoice.currency_id.is_zero(invoice.amount_residual)
payments = env["account.payment"].search([("partner_id", "=", customer.id)])
assert len(payments) == 2 and sorted(payments.mapped("amount")) == [47500, 50000]
assert set(payments.ids) == set(invoice.matched_payment_ids.ids)
assert len(set(payments.mapped("sat_sale_key"))) == 2 and all(payments.mapped("sat_sale_key"))
stock = finished.with_context(location=warehouse.lot_stock_id.id)
assert (stock.qty_available, stock.free_qty) == (0, 0)
print("Native factory audit passed: received 2000, consumed 1010 + 700, raw 290, produced 1000, scrapped 25, released and dispatched 975, second batch held 700; one vendor bill, one customer invoice, four payments")
