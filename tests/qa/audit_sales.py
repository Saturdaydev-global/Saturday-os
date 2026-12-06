"""Independent native readback after the committed HTTP sales race."""
import os

if os.environ.get("SAT_QA_DISPOSABLE") != "1" or env.cr.dbname != "saturday":
    raise RuntimeError("Disposable QA database required")
partners = env["res.partner"].search([("name", "=", "QA Committed Sales Customer")])
assert len(partners) == 1
orders = env["sale.order"].search([("partner_id", "=", partners.id)])
assert len(orders) == 2, f"Expected 2 committed orders, got {len(orders)}"
cancelled = orders.filtered(lambda o: o.state == "cancel")
delivered = orders - cancelled
assert len(cancelled) == len(delivered) == 1
assert cancelled.picking_ids and all(p.state == "cancel" for p in cancelled.picking_ids)
assert delivered.picking_ids and all(p.state == "done" for p in delivered.picking_ids)
invoices = env["account.move"].search([
    ("partner_id", "=", partners.id), ("move_type", "=", "out_invoice"),
])
assert len(invoices) == 2 and all(m.state == "posted" for m in invoices)
reversals = env["account.move"].search([
    ("partner_id", "=", partners.id), ("move_type", "=", "out_refund"),
])
assert len(reversals) == 1 and reversals.state == "posted"
assert reversals.reversed_entry_id in cancelled.invoice_ids
invoice = delivered.invoice_ids.filtered(lambda m: m.move_type == "out_invoice")
assert len(invoice) == 1 and invoice.currency_id.name == "LKR"
assert invoice.currency_id.compare_amounts(invoice.amount_total, 400) == 0
assert invoice.currency_id.is_zero(invoice.amount_residual)
payments = env["account.payment"].search([("partner_id", "=", partners.id)])
assert len(payments) == 2, f"Expected 2 committed payments, got {len(payments)}"
assert sorted(payments.mapped("amount")) == [150, 250]
assert len(set(payments.mapped("sat_sale_key"))) == 2 and all(payments.mapped("sat_sale_key"))
assert payments == invoice.matched_payment_ids or set(payments.ids) == set(invoice.matched_payment_ids.ids)
products = delivered.order_line.product_id
assert len(products) == 2
for product in products.with_context(location=delivered.warehouse_id.lot_stock_id.id):
    assert (product.qty_available, product.free_qty) == (8, 8)
print("Native committed audit passed: 2 orders, 2 invoices, 1 reversal, 2 payments; remaining stock 8 each")
