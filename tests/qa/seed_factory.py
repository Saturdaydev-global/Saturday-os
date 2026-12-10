"""Create synthetic factory master data only; transactions are performed by HTTP clients."""
import json
import os

from odoo import Command
from odoo.tests.common import new_test_user

if os.environ.get("SAT_QA_DISPOSABLE") != "1" or env.cr.dbname != "saturday":
    raise RuntimeError("Disposable QA database required")
password = os.environ["SAT_QA_PASSWORD"]
assert len(password) >= 16
prefix = os.environ.get("SAT_QA_FACTORY_PREFIX", "qa_factory")
assert prefix in ("qa_factory", "qa_operator")
full_day = prefix == "qa_factory" and os.environ.get("SAT_QA_FACTORY_FULL_DAY") == "1"
assert not env["res.users"].search_count([("login", "=", prefix + "_buyer")])
main_company = env.company
currency = env.ref("base.LKR")
currency.active = True
company = env["res.company"].create({"name": "QA Integrated Factory" if prefix == "qa_factory" else "QA Operator Factory", "currency_id": currency.id})
env = env(context=dict(env.context, allowed_company_ids=[company.id]))
warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
if not warehouse:
    warehouse = env["stock.warehouse"].create({
        "name": "QA Integrated Warehouse", "code": "QIF", "company_id": company.id,
    })
assert warehouse.delivery_steps == "ship_only" and warehouse.manufacture_steps == "mrp_one_step"
hold = env["stock.location"].create({
    "name": "QA Integrated Curing", "usage": "internal",
    "location_id": warehouse.view_location_id.id, "company_id": company.id,
})
warehouse.sat_production_hold_id = hold
for login, groups in (
    ("qa_factory_buyer", "purchase.group_purchase_manager,stock.group_stock_manager,account.group_account_manager,account.group_account_readonly"),
    ("qa_factory_worker", "mrp.group_mrp_user"),
    ("qa_factory_manager", "mrp.group_mrp_manager"),
    ("qa_factory_sales_a", "stock.group_stock_user,sales_team.group_sale_salesman,account.group_account_invoice"),
    ("qa_factory_sales_b", "stock.group_stock_user,sales_team.group_sale_salesman,account.group_account_invoice"),
    ("qa_factory_denied", ""),
):
    if full_day and login in ("qa_factory_sales_a", "qa_factory_sales_b"):
        groups += ",base.group_partner_manager"
    if prefix == "qa_operator" and login == "qa_factory_sales_a":
        groups += ",base.group_partner_manager"
    if prefix == "qa_operator" and login == "qa_factory_sales_b":
        groups = "stock.group_stock_manager,sales_team.group_sale_manager,account.group_account_manager,base.group_partner_manager"
    user = new_test_user(env, login=login.replace("qa_factory", prefix, 1), groups="base.group_user" + ("," + groups if groups else ""),
                         company_id=company.id)
    user.write({"password": password})
if full_day:
    for role, groups in (
        ("hr", "hr.group_hr_manager,hr_attendance.group_hr_attendance_user,account.group_account_manager,account.group_account_readonly"),
        ("sales_manager", "stock.group_stock_manager,sales_team.group_sale_manager,account.group_account_manager,base.group_partner_manager"),
    ):
        user = new_test_user(env, login="qa_factory_" + role, groups="base.group_user," + groups,
                             company_id=company.id)
        user.write({"password": password})
foreign = new_test_user(env(context=dict(env.context, allowed_company_ids=[main_company.id])), login=prefix + "_foreign",
                        groups="base.group_user,stock.group_stock_user", company_id=main_company.id)
foreign.write({"password": password})

def account(code, kind, reconcile=False):
    return env["account.account"].create({
        "name": "QA Factory " + code, "code": code, "account_type": kind,
        "reconcile": reconcile, "company_ids": [Command.set(company.ids)],
    })

receivable = account("110000", "asset_receivable", True)
payable = account("210000", "liability_payable", True)
income = account("400000", "income")
expense = account("600000", "expense")
cash = account("100000", "asset_cash")
purchase = env["account.journal"].create({
    "name": "QA Factory Purchases", "code": "QFP", "type": "purchase", "company_id": company.id,
})
env["account.journal"].create({
    "name": "QA Factory Sales", "code": "QFS", "type": "sale",
    "company_id": company.id, "default_account_id": income.id,
})
journal = env["account.journal"].create({
    "name": "QA Factory Cash", "code": "QFC", "type": "cash",
    "company_id": company.id, "default_account_id": cash.id,
})
inbound = journal.inbound_payment_method_line_ids[:1]
outbound = journal.outbound_payment_method_line_ids[:1]
assert inbound and outbound
(inbound | outbound).payment_account_id = cash
pricelist = env["product.pricelist"].create({
    "name": "QA Factory LKR", "currency_id": currency.id, "company_id": company.id,
})
supplier = env["res.partner"].create({
    "name": "QA Factory Supplier", "company_id": company.id,
    "supplier_rank": 1, "property_account_payable_id": payable.id,
})
customer = env["res.partner"].create({
    "name": "QA Factory Held Probe" if full_day else "QA Factory Customer", "company_id": company.id, "customer_rank": 1,
    "property_account_receivable_id": receivable.id,
    "property_account_payable_id": payable.id, "property_product_pricelist": pricelist.id,
})
employee = env["hr.employee"].create({"name": "QA Factory Receiver", "company_id": company.id})
raw = env["product.product"].create({
    "name": "QA Factory Cement", "type": "consu", "is_storable": True,
    "sat_raw_material": True, "purchase_ok": True, "sale_ok": False,
    "purchase_method": "receive", "company_id": company.id,
    "property_account_expense_id": expense.id, "supplier_taxes_id": [Command.clear()],
})
finished = env["product.product"].create({
    "name": "QA Factory Paver", "type": "consu", "is_storable": True, "tracking": "lot",
    "sale_ok": True, "company_id": company.id, "invoice_policy": "order",
    "list_price": 100, "property_account_income_id": income.id, "taxes_id": [Command.clear()],
})
bom = env["mrp.bom"].create({
    "product_tmpl_id": finished.product_tmpl_id.id, "product_id": finished.id,
    "product_qty": 1, "product_uom_id": finished.uom_id.id, "consumption": "flexible",
    "company_id": company.id, "bom_line_ids": [Command.create({
        "product_id": raw.id, "product_qty": 1, "product_uom_id": raw.uom_id.id,
    })],
})
assert not raw.qty_available and not finished.qty_available
if prefix == "qa_operator":
    env["stock.quant"]._update_available_quantity(raw, warehouse.lot_stock_id, 1000)
    env["ir.default"].set("res.partner", "property_account_receivable_id", receivable.id, company_id=company.id)
    env["ir.default"].set("res.partner", "property_account_payable_id", payable.id, company_id=company.id)
    env["ir.default"].set("res.partner", "property_product_pricelist", pricelist.id, company_id=company.id)
extra = {}
if full_day:
    contact = env["res.partner"].create({
        "name": "QA Factory Employee Contact", "company_id": company.id,
        "property_account_payable_id": payable.id,
    })
    employee.work_contact_id = contact
    utility_supplier = env["res.partner"].create({
        "name": "QA Factory Utility Supplier", "company_id": company.id,
        "supplier_rank": 1, "property_account_payable_id": payable.id,
    })
    utility_product = env["product.product"].create({
        "name": "QA Factory Utility Service", "type": "service", "purchase_ok": True,
        "company_id": company.id, "property_account_expense_id": expense.id,
        "supplier_taxes_id": [Command.clear()],
    })
    env["ir.default"].set("res.partner", "property_account_receivable_id", receivable.id, company_id=company.id)
    env["ir.default"].set("res.partner", "property_account_payable_id", payable.id, company_id=company.id)
    env["ir.default"].set("res.partner", "property_product_pricelist", pricelist.id, company_id=company.id)
    extra = {"contact": contact.id, "utility_supplier": utility_supplier.id,
             "utility_product": utility_product.id, "purchase_journal": purchase.id}
env.cr.commit()
print(json.dumps({
    **extra,
    "company": company.id, "currency": currency.id, "warehouse": warehouse.id,
    "receipt_type": warehouse.in_type_id.id, "supplier": supplier.id, "customer": customer.id,
    "employee": employee.id, "raw": raw.id, "raw_uom": raw.uom_id.id,
    "finished": finished.id, "template": finished.product_tmpl_id.id,
    "bom_line": bom.bom_line_ids.id, "journal": journal.id,
    "outbound": outbound.id, "inbound": inbound.id,
}))
