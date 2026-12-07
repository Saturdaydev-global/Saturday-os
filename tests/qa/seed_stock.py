"""Run only inside an Odoo shell on a fresh disposable QA database."""
import json
import os

from odoo import Command
from odoo.tests.common import new_test_user

if os.environ.get("SAT_QA_DISPOSABLE") != "1" or env.cr.dbname != "saturday":
    raise RuntimeError("Refusing to seed outside the explicitly disposable saturday database")
password = os.environ["SAT_QA_PASSWORD"]
if len(password) < 16:
    raise ValueError("Use a random QA password of at least 16 characters")
if env["res.users"].search_count([("login", "in", ["qa_stock", "qa_denied"])]):
    raise RuntimeError("Start with a fresh database; QA users already exist")

company = env.company
warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
assert warehouse
for login, groups in [
    ("qa_stock", "base.group_user,stock.group_stock_user"),
    ("qa_denied", "base.group_user"),
    ("qa_receiving", "base.group_user,stock.group_stock_user,purchase.group_purchase_user"),
]:
    user = new_test_user(env, login=login, groups=groups, company_id=company.id)
    user.write({"password": password})

def attribute(name, names):
    record = env["product.attribute"].create({"name": name, "create_variant": "always"})
    return record, env["product.attribute.value"].create([
        {"name": value, "attribute_id": record.id} for value in names
    ])

size, sizes = attribute("QA Size", ["4×4", "4×8"])
colour, colours = attribute("QA Colour", ["Red", "Black"])
kind, kinds = attribute("QA Type", ["Plain"])
template = env["product.template"].create({
    "name": "QA Synthetic Interlock",
    "type": "consu",
    "is_storable": True,
    "sale_ok": True,
    "company_id": company.id,
    "attribute_line_ids": [
        Command.create({"attribute_id": a.id, "value_ids": [Command.set(v.ids)]})
        for a, v in [(size, sizes), (colour, colours), (kind, kinds)]
    ],
})

def variant(s, c):
    matching = template.product_variant_ids.filtered(
        lambda p: set(p.product_template_attribute_value_ids.product_attribute_value_id.ids)
        == {s.id, c.id, kinds[0].id}
    )
    assert len(matching) == 1
    return matching

red = variant(sizes[0], colours[0])
zero = variant(sizes[1], colours[0])
excluded = variant(sizes[1], colours[1])
red.default_code = "QA-RED-100"
zero.default_code = "QA-RED-ZERO"
excluded.active = False
# A persisted reservation needs a real move line; the inventory scheduler
# reconciles orphan reserved quants, unlike a transactional HttpCase.
env["stock.quant"]._update_available_quantity(red, warehouse.lot_stock_id, 100)
destination = warehouse.out_type_id.default_location_dest_id
assert destination and destination != warehouse.lot_stock_id
picking = env["stock.picking"].create({
    "picking_type_id": warehouse.out_type_id.id,
    "company_id": company.id,
    "location_id": warehouse.lot_stock_id.id,
    "location_dest_id": destination.id,
    "move_ids": [Command.create({
        "product_id": red.id,
        "product_uom": red.uom_id.id,
        "product_uom_qty": 25,
        "location_id": warehouse.lot_stock_id.id,
        "location_dest_id": destination.id,
        "company_id": company.id,
    })],
})
picking.action_confirm()
picking.action_assign()
assert picking.state == "assigned" and picking.move_ids.quantity == 25
stock = red.with_context(location=warehouse.lot_stock_id.id)
assert (stock.qty_available, stock.free_qty) == (100, 75)

foreign = env["res.company"].create({"name": "QA Foreign Company"})
foreign_template = env["product.template"].with_company(foreign).create({
    "name": "QA Foreign Product", "type": "consu", "is_storable": True,
    "sale_ok": True, "company_id": foreign.id,
})
warehouses = env["stock.warehouse"].with_company(foreign)
foreign_warehouse = warehouses.search([("company_id", "=", foreign.id)], limit=1)
if not foreign_warehouse:
    foreign_warehouse = warehouses.create({
        "name": "QA Foreign Warehouse", "code": "QAF", "company_id": foreign.id,
    })
assert foreign_warehouse.company_id == foreign and foreign_warehouse.lot_stock_id
currency = env.ref("base.LKR")
currency.active = True
raw = env["product.product"].create({
    "name": "QA Receiving Dolomite", "type": "consu", "is_storable": True,
    "purchase_ok": True, "sale_ok": False, "sat_raw_material": True, "company_id": company.id,
})
supplier = env["res.partner"].create({"name": "QA Receiving Supplier"})
employee = env["hr.employee"].create({"name": "QA Receiving Employee", "company_id": company.id})
warehouse.in_type_id.create_backorder = "ask"
receipt_ids = []
for _ in range(2):
    purchase = env["purchase.order"].create({
        "partner_id": supplier.id, "currency_id": currency.id, "picking_type_id": warehouse.in_type_id.id,
        "order_line": [Command.create({
            "product_id": raw.id, "product_qty": 10, "product_uom_id": raw.uom_id.id,
            "price_unit": 10, "date_planned": "2026-12-07 00:00:00",
        })],
    })
    purchase.button_confirm()
    receipt_ids.append(purchase.picking_ids.id)
env.cr.commit()
print(json.dumps({
    "receipts": receipt_ids, "receiver": employee.id, "receiving_raw": raw.id,
    "template": template.id, "warehouse": warehouse.id, "variant": red.id,
    "small": sizes[0].id, "large": sizes[1].id, "red": colours[0].id,
    "black": colours[1].id, "type": kinds[0].id,
    "foreign_template": foreign_template.id, "foreign_warehouse": foreign_warehouse.id,
}))
