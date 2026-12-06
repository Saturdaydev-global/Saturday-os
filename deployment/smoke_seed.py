# Run only against the disposable CI database via odoo shell.
import base64
from odoo import Command

company = env.company
warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
assert warehouse
user = env["res.users"].create({
    "name": "CI stock operator", "login": "sat_browser_test",
    "password": "ci-only-browser-password", "company_id": company.id,
    "company_ids": [Command.set([company.id])],
    "group_ids": [Command.set([env.ref("base.group_user").id, env.ref("stock.group_stock_user").id])],
})
product = env["product.template"].create({
    "name": "CI paving stone", "type": "consu", "is_storable": True,
    "sale_ok": True, "company_id": company.id,
})
env["stock.quant"]._update_available_quantity(product.product_variant_id, warehouse.lot_stock_id, 75)
attachment = env["ir.attachment"].create({
    "name": "CI restore evidence.txt", "type": "binary",
    "datas": base64.b64encode(b"Saturday OS restore rehearsal"),
    "res_model": "product.template", "res_id": product.id,
})
assert attachment.store_fname, "Expected an actual filestore object"
env.cr.commit()
