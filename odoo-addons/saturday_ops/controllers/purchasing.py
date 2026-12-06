from odoo import http
from odoo.http import request
from werkzeug.exceptions import NotFound

from .operations import json_response, parse_positive, require_stock_access


class Purchasing(http.Controller):
    @http.route('/sat/api/purchasing', type='http', auth='user', methods=['GET'])
    def materials(self, warehouse_id=None, page='1'):
        require_stock_access()
        env = request.env
        warehouses = env['stock.warehouse'].search([('company_id', '=', env.company.id)], order='id')
        warehouse = warehouses[:1]
        if warehouse_id:
            selected = parse_positive(warehouse_id, 'warehouse')
            warehouse = warehouses.filtered(lambda w: w.id == selected)
            if not warehouse:
                raise NotFound('Warehouse not found.')
        page_number = parse_positive(page, 'page', maximum=10000)
        domain = [('sat_raw_material', '=', True), ('is_storable', '=', True),
                  ('company_id', 'in', [False, env.company.id])]
        rows = []
        count = 0
        if warehouse:
            products = env['product.product'].with_context(location=warehouse.lot_stock_id.id)
            count = products.search_count(domain)
            records = products.search(domain, order='name,id', limit=50, offset=(page_number - 1) * 50)
            for product in records.read(['display_name', 'qty_available', 'free_qty', 'uom_id']):
                rows.append({
                    'id': product['id'], 'name': product['display_name'],
                    'onHand': product['qty_available'], 'available': product['free_qty'],
                    'unit': product['uom_id'][1],
                })
        return json_response({
            'warehouses': [{'id': w.id, 'name': w.name} for w in warehouses],
            'warehouseId': warehouse.id or 0,
            'rows': rows, 'count': count, 'page': page_number, 'pageSize': 50,
            'canPurchase': env.user.has_group('purchase.group_purchase_user'),
            'canPay': env.user.has_group('account.group_account_invoice'),
        })
