"""Committed synthetic sales fixtures; run on a disposable Sales-enabled Odoo."""
import json
import os

from odoo import Command
from odoo.tests.common import new_test_user

if os.environ.get("SAT_QA_DISPOSABLE") != "1" or env.cr.dbname != "saturday":
    raise RuntimeError("Disposable QA database required")
password = os.environ["SAT_QA_PASSWORD"]
assert len(password) >= 16
assert "sale.order" in env and "sat_sale_key" in env["sale.order"]._fields
assert not env["res.users"].search_count([("login", "in", ["qa_sale_a", "qa_sale_b"])])
company = env.company
currency = env.ref("base.LKR")
currency.active = True
company.currency_id = currency
warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
assert warehouse and warehouse.delivery_steps == "ship_only"
for login in ("qa_sale_a", "qa_sale_b"):
    user = new_test_user(env, login=login,
        groups="base.group_user,base.group_partner_manager,stock.group_stock_user,sales_team.group_sale_salesman,account.group_account_invoice",
        company_id=company.id)
    user.write({"password": password})

def account(code, kind, reconcile=False):
    return env["account.account"].create({
        "name": "QA " + code, "code": code, "account_type": kind,
        "reconcile": reconcile, "company_ids": [Command.set(company.ids)],
    })

receivable = account("QA110", "asset_receivable", True)
payable = account("QA210", "liability_payable", True)
income = account("QA400", "income")
cash = account("QA100", "asset_cash")
env["ir.default"].set("res.partner", "property_account_receivable_id", receivable.id, company_id=company.id)
env["ir.default"].set("res.partner", "property_account_payable_id", payable.id, company_id=company.id)
env["account.journal"].create({
    "name": "QA sales journal", "code": "QASL", "type": "sale",
    "company_id": company.id, "default_account_id": income.id,
})
journal = env["account.journal"].create({
    "name": "QA cash journal", "code": "QACS", "type": "cash",
    "company_id": company.id, "default_account_id": cash.id,
})
method = journal.inbound_payment_method_line_ids[:1]
assert method
method.payment_account_id = cash
pricelist = env["product.pricelist"].create({
    "name": "QA LKR", "currency_id": currency.id, "company_id": company.id,
})
partner = env["res.partner"].create({
    "name": "QA Committed Sales Customer", "company_id": company.id,
    "customer_rank": 1, "property_account_receivable_id": receivable.id,
    "property_account_payable_id": payable.id, "property_product_pricelist": pricelist.id,
})
products = env["product.product"].create([{
    "name": "QA Race Product " + str(i), "type": "consu", "is_storable": True,
    "sale_ok": True, "company_id": company.id, "invoice_policy": "order",
    "list_price": 100, "property_account_income_id": income.id, "taxes_id": [Command.clear()],
} for i in range(2)])
for product in products:
    env["stock.quant"]._update_available_quantity(product, warehouse.lot_stock_id, 10)
env.cr.commit()
print(json.dumps({"warehouse": warehouse.id, "customer": partner.id, "method": method.id,
                  "products": products.ids, "templates": products.product_tmpl_id.ids}))
