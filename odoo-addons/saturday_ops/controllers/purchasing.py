import hashlib
import json
import math
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from psycopg2 import IntegrityError
from odoo import http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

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


    def _receipt_domain(self):
        return [
            ('company_id', '=', request.env.company.id),
            ('picking_type_id.code', '=', 'incoming'),
            ('move_ids', 'any', [('purchase_line_id', '!=', False),
                                ('product_id.sat_raw_material', '=', True)]),
            ('state', 'not in', ['draft', 'cancel']),
        ]

    def _receipt_access(self):
        require_stock_access()
        if not request.env.user.has_group('purchase.group_purchase_user'):
            raise Forbidden('Purchasing access is required.')

    def _receipt_scope(self):
        env = request.env
        return hashlib.sha256(f'{env.cr.dbname}:{env.uid}:{env.company.id}'.encode()).hexdigest()

    def _receipt_row(self, picking):
        moves = picking.move_ids.filtered(lambda m: m.state != 'cancel')
        supported = bool(moves) and all(
            m.purchase_line_id and m.product_id.sat_raw_material
            and m.product_id.tracking == 'none'
            and not any(line.package_id or line.result_package_id or line.owner_id for line in m.move_line_ids)
            for m in moves)
        backorders = request.env['stock.picking'].search([
            ('company_id', '=', request.env.company.id), ('backorder_id', '=', picking.id),
        ], order='id')
        return {
            'id': picking.id, 'name': picking.name, 'supplier': picking.partner_id.display_name,
            'state': picking.state, 'origin': picking.origin or '',
            'deliveryNote': picking.sat_delivery_note or '',
            'representative': picking.sat_supplier_representative or '',
            'employeeId': picking.sat_receiving_employee_id.id or 0,
            'canReceive': supported and picking.state in ('assigned', 'confirmed', 'partially_available'),
            'keepsBackorders': picking.picking_type_id.create_backorder != 'never',
            'backorders': [{'id': row.id, 'name': row.name} for row in backorders],
            'moves': [{
                'id': move.id, 'name': move.product_id.display_name,
                'unit': move.product_uom.name, 'ordered': move.product_uom_qty,
                'quantity': move.quantity if picking.state == 'done' else 0,
            } for move in moves],
        }

    @http.route('/sat/api/purchasing/receipts', type='http', auth='user', methods=['GET'])
    def receipts(self, warehouse_id=None, page='1', receipt_id=None):
        self._receipt_access()
        env = request.env
        warehouse = env['stock.warehouse'].search([
            ('id', '=', parse_positive(warehouse_id, 'warehouse')),
            ('company_id', '=', env.company.id),
        ], limit=1)
        if not warehouse:
            raise NotFound('Warehouse not found.')
        domain = self._receipt_domain() + [('picking_type_id.warehouse_id', '=', warehouse.id)]
        model = env['stock.picking']
        if receipt_id:
            picking = model.search(domain + [('id', '=', parse_positive(receipt_id, 'receipt'))], limit=1)
            if not picking:
                raise NotFound('Receipt not found.')
            return json_response(self._receipt_row(picking))
        page_number = parse_positive(page, 'page', maximum=10000)
        rows = model.search(domain, order='id desc', limit=50, offset=(page_number - 1) * 50)
        employees = env['hr.employee.public'].search([('company_id', '=', env.company.id)], order='name,id', limit=501)
        if len(employees) > 500:
            raise BadRequest('Receiving employee list exceeds 500 records.')
        return json_response({
            'csrf': request.csrf_token(), 'scope': self._receipt_scope(),
            'rows': [self._receipt_row(row) for row in rows],
            'employees': [{'id': employee.id, 'name': employee.name} for employee in employees],
            'count': model.search_count(domain), 'pageSize': 50,
        })

    @http.route('/sat/api/purchasing/receive', type='http', auth='user', methods=['POST'], csrf=True)
    def receive(self, payload=None, scope=None):
        self._receipt_access()
        env = request.env
        def failure(message, status, recorded=None):
            result = {'error': message}
            if recorded is not None:
                result['recorded'] = recorded
            return request.make_json_response(result, status=status, headers=[('Cache-Control', 'no-store')])
        if scope != self._receipt_scope():
            return failure('Sign in to the original company and user.', 409)
        try:
            if not isinstance(payload, str) or len(payload) > 40000:
                raise ValueError()
            data = json.loads(payload)
            if not isinstance(data, dict) or type(data.get('receiptId')) is not int:
                raise ValueError()
            note = data['deliveryNote'].strip()
            representative = data['representative'].strip()
            employee_id = data['employeeId']
            quantities = data['quantities']
            if (not 1 <= len(note) <= 120 or not 1 <= len(representative) <= 120
                    or type(employee_id) is not int or employee_id <= 0
                    or not isinstance(quantities, dict) or not quantities or len(quantities) > 500
                    or not all(k.isascii() and k.isdigit() and str(int(k)) == k and int(k) > 0
                               and type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1000000000
                               for k, v in quantities.items()) or not any(quantities.values())):
                raise ValueError()
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            return failure('Enter receipt quantities and complete delivery evidence.', 400, False)
        try:
            with env.cr.savepoint():
                picking = env['stock.picking'].search(self._receipt_domain() + [
                    ('id', '=', data['receiptId']),
                ], limit=1)
                if not picking:
                    return failure('Receipt not found.', 404)
                picking.check_access('write')
                if picking.try_lock_for_update() != picking:
                    return failure('Receipt is being updated. Reopen the same receipt and retry.', 409)
                picking.invalidate_recordset()
                moves = picking.move_ids.filtered(lambda m: m.state != 'cancel').sorted('id')
                moves.check_access('read')
                if picking.state == 'done':
                    actual = {str(m.id): m.quantity for m in moves if m.quantity > 0}
                    submitted = {key: value for key, value in quantities.items() if value > 0}
                    if (actual != submitted or picking.sat_delivery_note != note
                            or picking.sat_supplier_representative != representative
                            or picking.sat_receiving_employee_id.id != employee_id):
                        return failure('This receipt has already been recorded with different details.', 409)
                    return json_response(dict(self._receipt_row(picking), recorded=True))
                if not self._receipt_row(picking)['canReceive']:
                    return failure('This receipt needs a native tracked, packaged or other specialized transfer.', 400, False)
                moves.check_access('write')
                if moves.try_lock_for_update() != moves:
                    return failure('Receipt quantities are being updated. Retry the same receipt.', 409)
                moves.invalidate_recordset()
                if set(quantities) != {str(m.id) for m in moves}:
                    return failure('Receipt lines changed. Reload the original receipt.', 409)
                employee = env['hr.employee.public'].search([
                    ('id', '=', employee_id), ('company_id', '=', env.company.id),
                ], limit=1)
                if not employee:
                    return failure('Receiving employee not found.', 400, False)
                partial = False
                for move in moves:
                    qty = quantities[str(move.id)]
                    if (abs(move.product_uom.round(qty) - qty) > 1e-8
                            or move.product_uom.compare(qty, move.product_uom_qty) > 0):
                        raise ValidationError('Enter quantities within the ordered amount and native unit precision.')
                    partial |= move.product_uom.compare(qty, move.product_uom_qty) < 0
                if partial and picking.picking_type_id.create_backorder == 'never':
                    raise ValidationError('This receipt type is configured to cancel shortages. A manager must configure backorders before receiving partially here.')
                picking.write({
                    'sat_delivery_note': note, 'sat_supplier_representative': representative,
                    'sat_receiving_employee_id': employee.id,
                })
                for move in moves:
                    qty = quantities[str(move.id)]
                    move.quantity = qty
                    move.picked = bool(qty)
                # The operator explicitly keeps the unreceived quantities; never cancel a shortage silently.
                picking.with_context(skip_backorder=True).button_validate()
                if picking.state != 'done':
                    raise ValidationError('Native receipt validation did not complete.')
                result = dict(self._receipt_row(picking), recorded=True)
            return json_response(result)
        except AccessError:
            return failure('Receiving permission is required.', 403)
        except (UserError, ValidationError) as exc:
            return failure(str(exc), 400, False)
        except IntegrityError as exc:
            if exc.diag.constraint_name and 'sat_delivery_note_unique' in exc.diag.constraint_name:
                return failure('This supplier delivery note already belongs to a receipt. Reopen that receipt.', 409)
            raise
