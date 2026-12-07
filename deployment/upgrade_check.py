"""Validate old factory data after updating the Saturday addon, then export a synthetic replay."""
import json
import os

if os.environ.get("SAT_QA_DISPOSABLE") != "1" or env.cr.dbname != "saturday":
    raise RuntimeError("Disposable upgrade fixture required")
company = env["res.company"].search([("name", "=", "QA Integrated Factory")])
assert len(company) == 1
env = env(context=dict(env.context, allowed_company_ids=[company.id]))
order = env["sale.order"].search([("company_id", "=", company.id), ("sat_sale_key", "!=", False)])
assert len(order) == 1 and order.sat_sale_hash
assert not order.sat_correction_key and not order.sat_credit_note_id
assert order.invoice_ids.state == "posted"
assert not order.warehouse_id.sat_material_stage_id
assert not env["stock.move"].search_count([("company_id", "=", company.id), ("sat_material_key", "!=", False)])
assert not env["stock.scrap"].search_count([("company_id", "=", company.id), ("sat_damage_key", "!=", False)])
assert order.user_id.login in ("qa_factory_sales_a", "qa_factory_sales_b")
assert len(order.order_line) == 1
line = order.order_line
print(json.dumps({
    "login": order.user_id.login, "order": order.id, "invoice": order.invoice_ids.id,
    "payload": {"key": order.sat_sale_key, "warehouseId": order.warehouse_id.id,
                "customerId": order.partner_id.id,
                "items": [{"productId": line.product_id.id, "quantity": int(line.product_uom_qty), "price": None}]},
}))
