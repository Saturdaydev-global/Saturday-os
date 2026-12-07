"""Seed the existing independent payment probe with a committed synthetic bill."""
import json
import os

from odoo import Command
from odoo.tests.common import new_test_user

if os.environ.get("SAT_QA_DISPOSABLE") != "1" or env.cr.dbname != "saturday":
    raise RuntimeError("Disposable QA database required")
password = os.environ["SAT_QA_PASSWORD"]
assert len(password) >= 16
assert not env["res.users"].search_count([("login", "=", "qa_vendor_payment")])
currency = env.ref("base.LKR")
currency.active = True
company = env["res.company"].create({
    "name": "QA Vendor Payment Company", "currency_id": currency.id,
})
env = env(context=dict(env.context, allowed_company_ids=[company.id]))
user = new_test_user(env, login="qa_vendor_payment",
                     groups="base.group_user,account.group_account_manager,account.group_account_readonly",
                     company_id=company.id)
user.write({"password": password})

def account(code, kind, reconcile=False):
    return env["account.account"].create({
        "name": "QA Vendor " + code, "code": code, "account_type": kind,
        "reconcile": reconcile, "company_ids": [Command.set(company.ids)],
    })

payable = account("200000", "liability_payable", True)
expense = account("600000", "expense")
cash = account("100000", "asset_cash")
purchase = env["account.journal"].create({
    "name": "QA Vendor Purchases", "code": "QVP", "type": "purchase",
    "company_id": company.id,
})
journal = env["account.journal"].create({
    "name": "QA Vendor Cash", "code": "QVC", "type": "cash",
    "company_id": company.id, "default_account_id": cash.id,
})
method = journal.outbound_payment_method_line_ids[:1]
assert method
method.payment_account_id = cash
supplier = env["res.partner"].create({
    "name": "QA Vendor Supplier", "company_id": company.id,
    "property_account_payable_id": payable.id,
})
material = env["product.product"].create({
    "name": "QA Vendor Material", "type": "consu", "is_storable": True,
    "sat_raw_material": True, "purchase_ok": True, "sale_ok": False,
    "company_id": company.id, "property_account_expense_id": expense.id,
})
bill = env["account.move"].create({
    "move_type": "in_invoice", "partner_id": supplier.id,
    "company_id": company.id, "journal_id": purchase.id,
    "currency_id": currency.id, "invoice_date": "2026-12-01",
    "ref": "QA-VENDOR-RACE",
    "invoice_line_ids": [Command.create({
        "product_id": material.id, "quantity": 1, "price_unit": 1000,
        "account_id": expense.id, "tax_ids": [Command.clear()],
    })],
})
bill.action_post()
assert bill.amount_residual == 1000
env.cr.commit()
print(json.dumps({
    "SAT_DB": env.cr.dbname, "SAT_USER": user.login, "SAT_COMPANY": str(company.id),
    "SAT_BILL": str(bill.id), "SAT_JOURNAL": str(journal.id),
    "SAT_METHOD": str(method.id), "SAT_AMOUNT": "200", "SAT_PAYMENT_DATE": "2026-12-07",
}))
