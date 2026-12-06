import base64

product = env["product.template"].search([("name", "=", "CI paving stone")])
assert len(product) == 1, "Restored product missing or duplicated"
warehouse = env["stock.warehouse"].search([("company_id", "=", product.company_id.id)], limit=1)
assert warehouse
variant = product.product_variant_id.with_context(location=warehouse.lot_stock_id.id)
assert variant.qty_available == 75 and variant.free_qty == 75, "Restored stock mismatch"
attachment = env["ir.attachment"].search([
    ("name", "=", "CI restore evidence.txt"),
    ("res_model", "=", "product.template"), ("res_id", "=", product.id),
])
assert len(attachment) == 1 and attachment.store_fname, "Restored attachment metadata missing"
assert base64.b64decode(attachment.datas) == b"Saturday OS restore rehearsal", "Restored filestore mismatch"
print("Restored stock and attachment verified in a new database and filestore")
