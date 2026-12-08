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
# Separate company for the full purchasing/utility browser journey.
buying_company = env["res.company"].create({"name": "QA Buying Company", "currency_id": currency.id})
buy = env(context=dict(env.context, allowed_company_ids=[buying_company.id]))
buy_warehouse = buy["stock.warehouse"].search([("company_id", "=", buying_company.id)], limit=1)
if not buy_warehouse:
    buy_warehouse = buy["stock.warehouse"].create({
        "name": "QA Buying Warehouse", "code": "QBW", "company_id": buying_company.id,
    })
buy_warehouse.in_type_id.create_backorder = "ask"
for login, groups in [
    ("qa_buying", "base.group_partner_manager,stock.group_stock_user,purchase.group_purchase_user,account.group_account_invoice"),
    ("qa_buying_finance", "account.group_account_invoice"),
    ("qa_buying_manager", "base.group_partner_manager,stock.group_stock_manager,purchase.group_purchase_manager,account.group_account_manager"),
]:
    user = new_test_user(buy, login=login, groups="base.group_user," + groups, company_id=buying_company.id)
    user.write({"password": password})

def buying_account(code, kind, reconcile=False):
    return buy["account.account"].create({
        "name": "QA Buying " + code, "code": code, "account_type": kind,
        "reconcile": reconcile, "company_ids": [Command.set(buying_company.ids)],
    })

buy_payable = buying_account("210000", "liability_payable", True)
buy_receivable = buying_account("110000", "asset_receivable", True)
buy_expense = buying_account("600000", "expense")
buy_cash_account = buying_account("100000", "asset_cash")
buy["ir.default"].set("res.partner", "property_account_payable_id", buy_payable.id, company_id=buying_company.id)
buy["ir.default"].set("res.partner", "property_account_receivable_id", buy_receivable.id, company_id=buying_company.id)
buy_purchase = buy["account.journal"].create({
    "name": "QA Buying Purchases", "code": "QBP", "type": "purchase", "company_id": buying_company.id,
})
buy_cash = buy["account.journal"].create({
    "name": "QA Buying Cash", "code": "QBC", "type": "cash", "company_id": buying_company.id,
    "default_account_id": buy_cash_account.id,
})
buy_method = buy_cash.outbound_payment_method_line_ids[:1]
buy_method.payment_account_id = buy_cash_account
buy_raw = buy["product.product"].create({
    "name": "QA Buying Cement", "type": "consu", "is_storable": True, "sat_raw_material": True,
    "purchase_ok": True, "sale_ok": False, "purchase_method": "receive", "company_id": buying_company.id,
    "property_account_expense_id": buy_expense.id, "supplier_taxes_id": [Command.clear()],
})
buy_service = buy["product.product"].create({
    "name": "QA Buying Utility", "type": "service", "purchase_ok": True, "sale_ok": False,
    "company_id": buying_company.id, "property_account_expense_id": buy_expense.id,
    "supplier_taxes_id": [Command.clear()],
})
buy_employee = buy["hr.employee"].create({"name": "QA Buying Receiver", "company_id": buying_company.id})
attendance_user = new_test_user(env, login="qa_attendance",
    groups="base.group_user,hr_attendance.group_hr_attendance_user", company_id=company.id)
attendance_user.write({"password": password})
for suffix in ("Desktop", "Mobile"):
    env["hr.employee"].create({"name": "QA Attendance " + suffix, "company_id": company.id})
hr_company = env["res.company"].create({"name": "QA HR Company", "currency_id": currency.id})
hr = env(context=dict(env.context, allowed_company_ids=[hr_company.id]))
def hr_account(code, kind, reconcile=False):
    return hr["account.account"].create({
        "name": "QA HR " + code, "code": code, "account_type": kind,
        "reconcile": reconcile, "company_ids": [Command.set(hr_company.ids)],
    })
hr_payable = hr_account("210000", "liability_payable", True)
hr_cash_account = hr_account("100000", "asset_cash")
hr_cash = hr["account.journal"].create({
    "name": "QA HR Cash", "code": "QHC", "type": "cash", "company_id": hr_company.id,
    "default_account_id": hr_cash_account.id,
})
hr_cash.outbound_payment_method_line_ids.payment_account_id = hr_cash_account
hr_fixtures = {}
for suffix in ("Desktop", "Mobile"):
    user = new_test_user(hr, login="qa_hr_" + suffix.lower(), company_id=hr_company.id,
        groups="base.group_user,hr.group_hr_manager,hr_attendance.group_hr_attendance_user,account.group_account_manager,account.group_account_readonly")
    user.write({"password": password})
    contact = hr["res.partner"].create({"name": "QA HR Contact " + suffix, "company_id": hr_company.id,
        "property_account_payable_id": hr_payable.id})
    worker = hr["hr.employee"].create({"name": "QA Salary " + suffix, "company_id": hr_company.id,
        "work_contact_id": contact.id})
    hr["hr.attendance"].create({"employee_id": worker.id, "check_in": "2024-03-02 02:30:00",
        "check_out": "2024-03-02 10:30:00"})
    payment_records = hr["account.payment"].create([{
        "partner_id": contact.id, "partner_type": "supplier", "payment_type": "outbound",
        "journal_id": hr_cash.id, "amount": amount, "date": day,
    } for amount, day in ((25.25, "2024-03-01"), (70.0, "2024-03-10"))])
    payment_records.action_post()
    assert all(p.state == "paid" and p.move_id.state == "posted" and p.name for p in payment_records)
    advance_payment, salary_payment = payment_records
    hr_fixtures[suffix] = {"employee": worker.id, "advance_number": advance_payment.name,
        "salary_number": salary_payment.name, "salary_payment": salary_payment.id,
        "salary_move": salary_payment.move_id.id, "journal": hr_cash.id, "company": hr_company.id}
env.cr.commit()
print(json.dumps({
    "hr": hr_fixtures,
    "buying_warehouse": buy_warehouse.id, "buying_raw": buy_raw.id, "buying_service": buy_service.id,
    "buying_employee": buy_employee.id, "buying_journal": buy_purchase.id, "buying_method": buy_method.id,
    "receipts": receipt_ids, "receiver": employee.id, "receiving_raw": raw.id,
    "template": template.id, "warehouse": warehouse.id, "variant": red.id,
    "small": sizes[0].id, "large": sizes[1].id, "red": colours[0].id,
    "black": colours[1].id, "type": kinds[0].id,
    "foreign_template": foreign_template.id, "foreign_warehouse": foreign_warehouse.id,
}))
