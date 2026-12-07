import hashlib
import json
import math
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from uuid import UUID

from psycopg2 import IntegrityError
from odoo import Command, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from .operations import json_response, parse_positive, require_stock_access
from .sales import label, money, positive


class Purchasing(http.Controller):
    @http.route('/sat/api/purchasing', type='http', auth='user', methods=['GET'])
    def materials(self, warehouse_id=None, page='1'):
        env = request.env
        can_pay = env.user.has_group('account.group_account_invoice')
        if not env.user.has_group('stock.group_stock_user'):
            if not can_pay or warehouse_id:
                require_stock_access()
            return json_response({
                'warehouses': [], 'warehouseId': 0, 'rows': [], 'count': 0,
                'page': 1, 'pageSize': 50, 'canStock': False,
                'canPurchase': env.user.has_group('purchase.group_purchase_user'),
                'canPay': True,
            })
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
            'canStock': True, 'canPay': can_pay,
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


    def _supplier_domain(self):
        return [('company_id', 'in', [False, request.env.company.id]), ('type', '=', 'contact'),
                ('supplier_rank', '>', 0)]

    def _supplier_row(self, partner):
        return {'id': partner.id, 'name': partner.name, 'phone': partner.phone or '', 'email': partner.email or '',
                'canEdit': partner.company_id == request.env.company and partner.has_access('write')}

    def _purchase_row(self, order):
        return {'id': order.id, 'name': order.name, 'supplier': order.partner_id.name,
                'date': str(order.date_order), 'state': order.state, 'reference': order.partner_ref or '',
                'currency': order.currency_id.name, 'total': order.amount_total, 'invoiceState': order.invoice_status,
                'lines': [{'name': line.product_id.display_name, 'unit': line.product_uom_id.name,
                           'quantity': line.product_qty, 'received': line.qty_received,
                           'unitPrice': line.price_unit} for line in order.order_line if not line.display_type],
                'receipts': [{'id': p.id, 'name': p.name, 'state': p.state} for p in order.picking_ids]}

    @http.route('/sat/api/purchasing/suppliers', type='http', auth='user', methods=['GET'])
    def suppliers(self, search='', page='1', material='', material_page='1'):
        self._receipt_access()
        env = request.env
        limit = 50
        offset = (parse_positive(page, 'page', maximum=10000) - 1) * limit
        material_offset = (parse_positive(material_page, 'page', maximum=10000) - 1) * limit
        partners = env['res.partner'].search(self._supplier_domain() + [('name', 'ilike', label(search, required=False))],
                                              order='name,id', limit=limit + 1, offset=offset)
        materials = env['product.product'].search([
            ('company_id', 'in', [False, env.company.id]), ('sat_raw_material', '=', True),
            ('is_storable', '=', True), ('purchase_ok', '=', True), ('name', 'ilike', label(material, required=False)),
        ], order='name,id', limit=limit + 1, offset=material_offset)
        return json_response({'csrf': request.csrf_token(), 'scope': self._receipt_scope(),
                              'canCreate': env['res.partner'].has_access('create'),
                              'suppliers': [self._supplier_row(p) for p in partners[:limit]],
                              'moreSuppliers': len(partners) > limit,
                              'materials': [{'id': p.id, 'name': p.display_name, 'unit': p.uom_id.name} for p in materials[:limit]],
                              'moreMaterials': len(materials) > limit})

    @http.route('/sat/api/purchasing/supplier-history', type='http', auth='user', methods=['GET'])
    def supplier_history(self, supplier_id=None, page='1'):
        self._receipt_access()
        env = request.env
        supplier = env['res.partner'].search(self._supplier_domain() + [
            ('id', '=', parse_positive(supplier_id, 'supplier'))], limit=1)
        if not supplier:
            raise NotFound('Supplier not found.')
        offset = (parse_positive(page, 'page', maximum=10000) - 1) * 25
        orders = env['purchase.order'].search([
            ('company_id', '=', env.company.id), ('partner_id', '=', supplier.id),
        ], order='date_order desc,id desc', limit=26, offset=offset)
        return json_response({'supplier': self._supplier_row(supplier),
                              'orders': [self._purchase_row(o) for o in orders[:25]], 'more': len(orders) > 25})

    @http.route('/sat/api/purchasing/supplier-write/<string:action>', type='http', auth='user', methods=['POST'], csrf=True)
    def supplier_write(self, action, payload=None, scope=None):
        self._receipt_access()
        env = request.env
        if scope != self._receipt_scope():
            raise Forbidden('Sign in to the original company and user.')
        if action not in ('supplier', 'edit', 'purchase'):
            raise NotFound()
        key = None
        def failure(message, status, recorded=None):
            result = {'error': message, 'scope': scope, 'requestKey': key}
            if recorded is not None:
                result['recorded'] = recorded
            return request.make_json_response(result, status=status, headers=[('Cache-Control', 'no-store')])
        try:
            if not isinstance(payload, str) or len(payload) > 40000:
                raise BadRequest('Invalid request.')
            data = json.loads(payload)
            if not isinstance(data, dict):
                raise BadRequest('Invalid request.')
            key = str(UUID(data['requestKey']))
            fingerprint = hashlib.sha256(json.dumps([env.uid, data], sort_keys=True, allow_nan=False).encode()).hexdigest()
            with env.cr.savepoint():
                if action == 'supplier':
                    result = self._create_supplier(data, key, fingerprint)
                elif action == 'edit':
                    result = self._edit_supplier(data)
                else:
                    result = self._create_purchase(data, key, fingerprint)
            return json_response({'recorded': True, 'scope': scope, 'requestKey': key, 'result': result})
        except AccessError:
            return failure('Native purchasing/contact permission is required.', 403)
        except Conflict as exc:
            return failure(exc.description, 409)
        except IntegrityError as exc:
            if exc.diag.constraint_name and any(s in exc.diag.constraint_name for s in ('sat_supplier_key_unique', 'sat_purchase_key_unique')):
                return failure('Request is being recorded. Retry the same key.', 409)
            raise
        except (BadRequest, NotFound) as exc:
            return failure(exc.description, exc.code, False)
        except (ValueError, TypeError, KeyError, UserError, ValidationError) as exc:
            return failure(str(exc) if isinstance(exc, (UserError, ValidationError)) else 'Invalid request.', 400, False)

    def _profile_values(self, data):
        return {'name': label(data.get('name')), 'phone': label(data.get('phone', ''), maximum=80, required=False),
                'email': label(data.get('email', ''), maximum=120, required=False)}

    def _create_supplier(self, data, key, fingerprint):
        env = request.env
        model = env['res.partner'].with_context(active_test=False)
        previous = model.search([('company_id', '=', env.company.id), ('sat_supplier_key', '=', key)], limit=1)
        if previous:
            if previous.sat_supplier_hash != fingerprint:
                raise Conflict('Request key already used with different data.')
            return self._supplier_row(previous)
        partner = env['res.partner'].create(dict(self._profile_values(data), company_id=env.company.id,
                                                 supplier_rank=1, type='contact'))
        partner._sat_bind_supplier_request(key, fingerprint)
        return self._supplier_row(partner)

    def _edit_supplier(self, data):
        env = request.env
        partner = env['res.partner'].search(self._supplier_domain() + [
            ('company_id', '=', env.company.id), ('id', '=', positive(data.get('supplierId')))], limit=1)
        if not partner:
            raise NotFound('Editable company supplier not found.')
        partner.check_access('write')
        if partner.try_lock_for_update() != partner:
            raise Conflict('Supplier is being updated. Retry.')
        partner.invalidate_recordset()
        values = self._profile_values(data)
        current = {k: partner[k] or '' for k in values}
        if current == values:
            return self._supplier_row(partner)
        if data.get('previous') != current:
            raise Conflict('Supplier details changed. Reopen the supplier before editing.')
        partner.write(values)
        return self._supplier_row(partner)

    def _create_purchase(self, data, key, fingerprint):
        env = request.env
        orders = env['purchase.order']
        previous = orders.search([('company_id', '=', env.company.id), ('sat_purchase_key', '=', key)], limit=1)
        if previous:
            if previous.sat_purchase_hash != fingerprint:
                raise Conflict('Request key already used with different data.')
            return self._purchase_row(previous)
        warehouse = env['stock.warehouse'].search([
            ('company_id', '=', env.company.id), ('id', '=', positive(data.get('warehouseId')))], limit=1)
        supplier = env['res.partner'].search(self._supplier_domain() + [
            ('id', '=', positive(data.get('supplierId')))], limit=1)
        if not warehouse or not supplier:
            raise NotFound('Warehouse or supplier not found.')
        currency = env.ref('base.LKR')
        if not currency.active:
            raise BadRequest('Configure LKR in Management.')
        local = ZoneInfo('Asia/Colombo')
        try:
            ordered = date.fromisoformat(data['date'])
            planned = date.fromisoformat(data['expected'])
            if ordered.isoformat() != data['date'] or planned.isoformat() != data['expected'] or planned < ordered:
                raise ValueError()
            ordered = datetime.combine(ordered, time.min, local).astimezone(timezone.utc).replace(tzinfo=None)
            planned = datetime.combine(planned, time.min, local).astimezone(timezone.utc).replace(tzinfo=None)
        except (ValueError, TypeError, KeyError, OverflowError):
            raise BadRequest('Enter valid purchase and expected delivery dates.')
        items = data.get('items')
        if not isinstance(items, list) or not 1 <= len(items) <= 50:
            raise BadRequest('Enter one to fifty purchase lines.')
        lines = []
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                raise BadRequest('Invalid purchase line.')
            product = env['product.product'].search([
                ('company_id', 'in', [False, env.company.id]), ('sat_raw_material', '=', True),
                ('is_storable', '=', True), ('purchase_ok', '=', True),
                ('id', '=', positive(item.get('productId')))], limit=1)
            qty = item.get('quantity')
            if (not product or product.id in seen or type(qty) not in (int, float) or not math.isfinite(qty)
                    or not 0 < qty <= 1_000_000_000 or abs(product.uom_id.round(qty) - qty) > 1e-8):
                raise BadRequest('Select distinct raw materials and valid quantities in their stock units.')
            seen.add(product.id)
            lines.append(Command.create({'product_id': product.id, 'product_qty': qty,
                                         'product_uom_id': product.uom_id.id,
                                         'price_unit': money(item.get('price'), allow_zero=True), 'date_planned': planned}))
        order = orders.create({'company_id': env.company.id, 'partner_id': supplier.id, 'currency_id': currency.id,
                               'picking_type_id': warehouse.in_type_id.id, 'date_order': ordered,
                               'partner_ref': label(data.get('reference', ''), required=False), 'order_line': lines})
        order._sat_bind_purchase_request(key, fingerprint)
        order.button_confirm()
        if order.state not in ('purchase', 'to approve'):
            raise UserError('Purchase was not confirmed or submitted for native approval.')
        return self._purchase_row(order)
