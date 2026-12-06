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
# Same native quant helpers used by the existing Odoo HTTP fixture.
# This establishes the read-only baseline, not proof of order reservation.
env["stock.quant"]._update_available_quantity(red, warehouse.lot_stock_id, 100)
env["stock.quant"]._update_reserved_quantity(red, warehouse.lot_stock_id, 25)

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
env.cr.commit()
print(json.dumps({
    "template": template.id, "warehouse": warehouse.id, "variant": red.id,
    "small": sizes[0].id, "large": sizes[1].id, "red": colours[0].id,
    "black": colours[1].id, "type": kinds[0].id,
    "foreign_template": foreign_template.id, "foreign_warehouse": foreign_warehouse.id,
}))
