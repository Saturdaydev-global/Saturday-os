from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from odoo import http
from odoo.http import request
from werkzeug.exceptions import BadRequest, NotFound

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


    @http.route('/sat/api/purchasing/material-history', type='http', auth='user', methods=['GET'])
    def material_history(self, warehouse_id=None, day=None, page='1'):
        require_stock_access()
        env = request.env
        warehouse = env['stock.warehouse'].search([
            ('company_id', '=', env.company.id),
            ('id', '=', parse_positive(warehouse_id, 'warehouse')),
        ], limit=1)
        if not warehouse:
            raise NotFound('Warehouse not found.')
        local_zone = ZoneInfo('Asia/Colombo')
        try:
            report_day = date.fromisoformat(day) if day is not None else datetime.now(local_zone).date()
            if day is not None and day != report_day.isoformat():
                raise ValueError()
            start = datetime.combine(report_day, time.min, local_zone).astimezone(timezone.utc).replace(tzinfo=None)
            end = datetime.combine(report_day + timedelta(days=1), time.min, local_zone).astimezone(timezone.utc).replace(tzinfo=None)
        except (ValueError, TypeError, OverflowError):
            raise BadRequest('Invalid report date.')
        page_number = parse_positive(page, 'page', maximum=10000)
        domain = [
            ('company_id', '=', env.company.id),
            ('state', '=', 'done'),
            ('product_id.sat_raw_material', '=', True),
            ('move_id.date', '>=', start),
            ('move_id.date', '<', end),
            '|', ('location_id', 'child_of', warehouse.lot_stock_id.id),
            ('location_dest_id', 'child_of', warehouse.lot_stock_id.id),
        ]
        lines = env['stock.move.line']
        rows = lines.search(domain, order='id desc', limit=50, offset=(page_number - 1) * 50)
        return json_response({
            'day': report_day.isoformat(), 'page': page_number, 'pageSize': 50,
            'count': lines.search_count(domain),
            'rows': [{
                'id': line.id, 'name': line.product_id.display_name,
                'reference': line.move_id.reference or '',
                'source': line.location_id.complete_name,
                'destination': line.location_dest_id.complete_name,
                'quantity': line.quantity, 'unit': line.product_uom_id.name,
                'lot': line.lot_id.name or '',
            } for line in rows],
        })
