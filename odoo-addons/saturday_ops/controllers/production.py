import hashlib
import json
import math
from datetime import date
from uuid import UUID, uuid4

from psycopg2 import IntegrityError
from odoo import Command, fields, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from .operations import json_response, parse_positive


def require_production(manager=False):
    group = 'mrp.group_mrp_manager' if manager else 'mrp.group_mrp_user'
    if not request.env.user.has_group(group):
        raise Forbidden('Manufacturing permission is required.')


def current_record(model, record_id, label, shared=False):
    env = request.env
    companies = [False, env.company.id] if shared else [env.company.id]
    if type(record_id) is not int and not (isinstance(record_id, str) and record_id.isascii() and record_id.isdigit()):
        raise BadRequest(f'Invalid {label}.')
    record = env[model].search([
        ('id', '=', parse_positive(record_id, label)), ('company_id', 'in', companies)
    ], limit=1)
    if not record:
        raise NotFound(f'{label} not found.')
    return record


def quantity(value, label, integer=False, maximum=10_000_000):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BadRequest(f'Invalid {label}.')
    if value < 0 or value > maximum or not math.isfinite(value) or (integer and int(value) != value):
        raise BadRequest(f'Invalid {label}.')
    return int(value) if integer else float(value)


def production_setup(product_id, warehouse_id):
    env = request.env
    product = current_record('product.product', product_id, 'Product', shared=True)
    warehouse = current_record('stock.warehouse', warehouse_id, 'Warehouse')
    if not product.is_storable or not product.sale_ok or product.tracking != 'lot':
        raise ValidationError('Select a stockable sale product configured for lot tracking.')
    if product.uom_id != env.ref('uom.product_uom_unit'):
        raise ValidationError('Finished products must use the native Units stock unit (one piece per unit).')
    if warehouse.manufacture_steps != 'mrp_one_step' or not warehouse.manu_type_id:
        raise ValidationError('The simple production entry requires one-step manufacturing.')
    warehouse._sat_check_hold(warehouse.sat_production_hold_id)
    bom = env['mrp.bom']._bom_find(product, picking_type=warehouse.manu_type_id,
                                  company_id=env.company.id, bom_type='normal')[product]
    if not bom or bom.operation_ids or bom.byproduct_ids or bom.product_uom_id != product.uom_id:
        raise ValidationError('Configure a simple manufacturing BOM in the product stock unit, without operations or by-products.')
    return product, warehouse, bom


def material_rows(product, bom, produced):
    _, lines = bom.explode(product, produced / bom.product_qty, picking_type=bom.picking_type_id)
    rows = []
    for line, data in lines:
        if line.child_bom_id and line.child_bom_id.type == 'phantom':
            continue
        if not line.product_id.is_storable or line.product_id.tracking != 'none':
            raise ValidationError('Components must be untracked, stockable materials.')
        rows.append({'id': line.id, 'name': line.product_id.display_name,
                     'unit': line.product_uom_id.name, 'expected': data['qty']})
    if not rows or len({r['id'] for r in rows}) != len(rows):
        raise ValidationError('A nonempty BOM with distinct component lines is required.')
    return rows


def batch_data(mo):
    employee = request.env['hr.employee.public'].with_context(active_test=False).search([
        ('id', '=', mo.sat_employee_id.id), ('company_id', '=', mo.company_id.id)], limit=1)
    return {'id': mo.id, 'name': mo.name, 'date': str(mo.sat_production_date),
            'product': mo.product_id.display_name, 'employee': employee.name or '',
            'lot': mo.sat_batch_lot_id.name or '',
            'warehouse': mo.sat_warehouse_id.name, 'produced': mo.product_qty,
            'rejected': mo.sat_rejected, 'damaged': mo.sat_damaged,
            'saleable': mo.product_qty - mo.sat_rejected - mo.sat_damaged if mo.sat_release_at else 0,
            'released': bool(mo.sat_release_at),
            'materials': [{'name': m.product_id.display_name, 'unit': m.product_uom.name,
                           'quantity': m.quantity if m.state == 'done' else 0}
                          for m in mo.move_raw_ids if not m.scrap_id]}


def production_scope():
    env = request.env
    return hashlib.sha256(f'{env.cr.dbname}:{env.uid}:{env.company.id}'.encode()).hexdigest()


def failure(message, status, recorded=None, **details):
    data = {'error': message, **details}
    if recorded is not None:
        data['recorded'] = recorded
    return request.make_json_response(data, status=status,
                                      headers=[('Cache-Control', 'no-store')])


class SaturdayProduction(http.Controller):
    @http.route('/sat/api/production/options', type='http', auth='user', methods=['GET'])
    def options(self):
        require_production()
        env = request.env
        employees = env['hr.employee.public'].search([('company_id', '=', env.company.id)], order='name,id')
        return json_response({'csrf': request.csrf_token(), 'scope': production_scope(),
                              'canRelease': env.user.has_group('mrp.group_mrp_manager'),
                              'companyId': env.company.id, 'userId': env.uid,
                              'employees': [{'id': e.id, 'name': e.name} for e in employees]})

    @http.route('/sat/api/production/materials', type='http', auth='user', methods=['GET'])
    def materials(self, product_id=None, warehouse_id=None, produced=None):
        require_production()
        try:
            product, _, bom = production_setup(product_id, warehouse_id)
            return json_response({'rows': material_rows(product, bom, parse_positive(produced, 'produced', maximum=10_000_000))})
        except (UserError, ValidationError) as exc:
            return failure(str(exc), 400)

    @http.route('/sat/api/production/history', type='http', auth='user', methods=['GET'])
    def history(self, page='1', day=''):
        require_production()
        env = request.env
        page = parse_positive(page, 'page', maximum=10000)
        domain = [('company_id', '=', env.company.id), ('sat_production_key', '!=', False)]
        if day:
            try:
                day = date.fromisoformat(day)
            except ValueError:
                raise BadRequest('Invalid report date.')
            domain.append(('sat_production_date', '=', day))
        orders = env['mrp.production'].search(domain, order='sat_production_date desc,id desc',
                                              limit=50, offset=(page - 1) * 50)
        return json_response({'rows': [batch_data(mo) for mo in orders],
                              'count': env['mrp.production'].search_count(domain)})

    @http.route('/sat/api/production/record', type='http', auth='user', methods=['POST'], csrf=True)
    def record(self, payload=None, scope=None, **kwargs):
        require_production()
        try:
            data = json.loads(payload or '')
            if not isinstance(data, dict):
                raise ValueError()
            key = str(UUID(data['requestKey']))
            signature = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'),
                                                  allow_nan=False).encode()).hexdigest()
        except (ValueError, TypeError, KeyError, AttributeError):
            return failure('Invalid production request.', 400)
        env = request.env
        if (data.get('companyId') != env.company.id or data.get('userId') != env.uid
                or (scope is not None and scope != production_scope())):
            return failure('Sign in to the original company and user before retrying.', 409)
        receipt = {'requestKey': key, 'scope': production_scope()}
        orders = env['mrp.production']
        previous = orders.search([('company_id', '=', env.company.id),
                                  ('sat_production_key', '=', key)], limit=1)
        if previous:
            if previous.sat_production_hash != signature:
                return failure('Request key already used with different data.', 409)
            return json_response(dict(batch_data(previous), recorded=True, **receipt))
        try:
            with env.cr.savepoint():
                mo = self._record(data, key, signature)
                result = dict(batch_data(mo), recorded=True, **receipt)
            return json_response(result)
        except AccessError:
            return failure('Manufacturing permission is required.', 403)
        except Conflict as exc:
            # Another session may have committed the same key. Preserve it for replay.
            return failure(exc.description, exc.code)
        except (BadRequest, NotFound) as exc:
            return failure(exc.description, exc.code, recorded=False, **receipt)
        except (UserError, ValidationError) as exc:
            return failure(str(exc), 400, recorded=False, **receipt)
        except IntegrityError as exc:
            if exc.diag.constraint_name and 'sat_request_unique' in exc.diag.constraint_name:
                return failure('Request is already being recorded. Retry with the same request key.', 409)
            raise

    def _record(self, data, key, signature):
        env = request.env
        produced = quantity(data.get('produced'), 'produced pieces', integer=True)
        rejected = quantity(data.get('rejected'), 'rejected pieces', integer=True)
        damaged = quantity(data.get('damaged'), 'damaged pieces', integer=True)
        if not produced or rejected + damaged > produced:
            raise BadRequest('Produced must be positive and losses cannot exceed production.')
        try:
            production_date = date.fromisoformat(data.get('date', ''))
        except (ValueError, TypeError):
            raise BadRequest('Invalid production date.')
        if production_date > fields.Date.context_today(env.user.with_context(tz='Asia/Colombo')):
            raise BadRequest('Production date cannot be in the future.')
        product, warehouse, bom = production_setup(data.get('productId'), data.get('warehouseId'))
        employee = current_record('hr.employee.public', data.get('employeeId'), 'Employee')
        expected = material_rows(product, bom, produced)
        actual = data.get('materials')
        if not isinstance(actual, dict) or set(actual) != {str(r['id']) for r in expected}:
            raise BadRequest('Enter actual consumption for every BOM line.')
        actual = {int(k): quantity(v, 'material consumption') for k, v in actual.items()}
        # Serialize competing requests against the native stock rows before MRP
        # reserves or consumes anything. Product locks also cover absent quants.
        lines = env['mrp.bom.line'].browse(sorted(actual))
        products = (lines.product_id | product).sorted('id')
        products.check_access('read')
        if products.try_lock_for_update() != products:
            raise Conflict('Stock is being used by another request. Retry.')
        quants = env['stock.quant'].search([
            ('company_id', '=', env.company.id),
            ('product_id', 'in', lines.product_id.ids),
            ('location_id', 'child_of', warehouse.lot_stock_id.id),
        ], order='id')
        if quants.try_lock_for_update() != quants:
            raise Conflict('Material stock is being updated by another request. Retry.')
        # Sum actual consumption in the component stock UoM, including BOMs
        # that use the same component on multiple lines.
        required = {}
        for line in lines:
            component = line.product_id
            value = actual[line.id]
            if abs(line.product_uom_id.round(value) - value) > 1e-8:
                raise ValidationError('Material quantity does not match its unit precision.')
            required[component] = required.get(component, 0) + line.product_uom_id._compute_quantity(
                value, component.uom_id, round=False)
        for component, needed in required.items():
            available = env['stock.quant']._get_available_quantity(component, warehouse.lot_stock_id)
            if component.uom_id.compare(available, needed) < 0:
                raise ValidationError(f'Insufficient available material: {component.display_name}.')
        # Generate a fresh native lot in the same transaction as the MO.
        # Use a fresh name even on racing duplicate requests; the MO key decides
        # which transaction wins and the losing lot rolls back.
        lot = env['stock.lot'].create({
            'name': f'SAT-{uuid4().hex}', 'product_id': product.id, 'company_id': env.company.id,
        })
        mo = env['mrp.production']._sat_create_batch({
            'company_id': env.company.id, 'product_id': product.id, 'product_qty': produced,
            'product_uom_id': product.uom_id.id, 'bom_id': bom.id,
            'picking_type_id': warehouse.manu_type_id.id,
            'location_src_id': warehouse.lot_stock_id.id,
            'location_dest_id': warehouse.sat_production_hold_id.id,
            'lot_producing_ids': [Command.set(lot.ids)], 'sat_batch_lot_id': lot.id,
            'sat_production_key': key, 'sat_production_hash': signature,
            'sat_production_date': production_date, 'sat_employee_id': employee.id,
            'sat_warehouse_id': warehouse.id, 'sat_rejected': rejected, 'sat_damaged': damaged,
        })
        if {m.bom_line_id.id for m in mo.move_raw_ids} != set(actual) or len(mo.move_raw_ids) != len(actual):
            raise ValidationError('The BOM changed; reload material quantities.')
        # Reserve actual net consumption, not the recipe estimate. Native MRP still checks BOM policy.
        for move in mo.move_raw_ids:
            value = actual[move.bom_line_id.id]
            if abs(move.product_uom.round(value) - value) > 1e-8:
                raise ValidationError('Material quantity does not match its unit precision.')
            move.product_uom_qty = value
        mo.action_confirm()
        mo.action_assign()
        for move in mo.move_raw_ids:
            value = actual[move.bom_line_id.id]
            if move.product_uom.compare(move.quantity, value) != 0:
                raise ValidationError(f'Insufficient available material: {move.product_id.display_name}.')
            move.picked = bool(value)
        mo.qty_producing = produced
        mo.with_context(skip_redirection=True).button_mark_done()
        if mo.state != 'done':
            raise ValidationError('Manufacturing requires additional native approval. Check the BOM consumption policy.')
        if any(m.product_uom.compare(m.quantity, actual[m.bom_line_id.id]) != 0
               for m in mo.move_raw_ids):
            raise ValidationError('Actual material consumption did not reconcile.')
        finished = mo.move_finished_ids.filtered(lambda m: m.state == 'done' and m.product_id == product)
        if (sum(finished.mapped('quantity')) != produced or
                any(ml.location_dest_id != mo.location_dest_id or ml.lot_id != lot
                    for ml in finished.move_line_ids)):
            raise ValidationError('Finished production did not arrive in the holding location.')
        self._require_batch_stock(mo, produced)
        self._scrap(mo, rejected, damaged)
        self._require_batch_stock(mo, produced - rejected - damaged)
        return mo

    def _require_batch_stock(self, mo, expected):
        lot = mo.sat_batch_lot_id
        if (not lot or lot.product_id != mo.product_id or lot.company_id != mo.company_id
                or mo.product_id.tracking != 'lot' or mo.lot_producing_ids != lot):
            raise ValidationError('Batch lot is missing or inconsistent. Reconcile in Management before release.')
        available = request.env['stock.quant']._get_available_quantity(
            mo.product_id, mo.location_dest_id, lot_id=lot, strict=True)
        if mo.product_uom_id.compare(available, expected) != 0:
            raise ValidationError('Batch holding stock does not reconcile. Check this lot before release.')

    def _scrap(self, mo, rejected, damaged):
        for loss in (rejected, damaged):
            if loss:
                scrap = request.env['stock.scrap'].create({
                    'company_id': mo.company_id.id, 'product_id': mo.product_id.id,
                    'product_uom_id': mo.product_uom_id.id, 'scrap_qty': loss,
                    'location_id': mo.location_dest_id.id, 'origin': mo.name,
                    'lot_id': mo.sat_batch_lot_id.id,
                })
                scrap.action_validate()
                if scrap.state != 'done':
                    raise ValidationError('Rejected or damaged stock could not be scrapped.')

    @http.route('/sat/api/production/release', type='http', auth='user', methods=['POST'], csrf=True)
    def release(self, batch_id=None, additional_rejected='0', additional_damaged='0', **kwargs):
        require_production(manager=True)
        mo = current_record('mrp.production', batch_id, 'Production batch')
        if not mo.sat_production_key or mo.state != 'done':
            raise NotFound('Production batch not found.')
        try:
            if not all(isinstance(v, str) and v.isascii() and v.isdigit() for v in (additional_rejected, additional_damaged)):
                raise ValueError()
            rejected, damaged = int(additional_rejected), int(additional_damaged)
            if max(rejected, damaged) > 10_000_000:
                raise ValueError()
        except ValueError:
            return failure('Enter nonnegative whole-piece quality losses.', 400)
        if mo.sat_release_at:
            if (rejected, damaged) != (mo.sat_release_rejected, mo.sat_release_damaged):
                return failure('Batch was already released with different quality losses. Refresh history.', 409)
            return json_response(batch_data(mo))
        try:
            with request.env.cr.savepoint():
                warehouse = mo.sat_warehouse_id
                warehouse._sat_check_hold(mo.location_dest_id)
                # Write the native MO first: concurrent releases conflict on the same row.
                held = mo.product_qty - mo.sat_rejected - mo.sat_damaged
                good = held - rejected - damaged
                if good < 0:
                    raise ValidationError('Additional losses cannot exceed held pieces.')
                mo._sat_write_release({
                    'sat_release_at': fields.Datetime.now(), 'sat_release_user_id': request.env.uid,
                    'sat_release_rejected': rejected, 'sat_release_damaged': damaged,
                    'sat_rejected': mo.sat_rejected + rejected, 'sat_damaged': mo.sat_damaged + damaged,
                })
                self._require_batch_stock(mo, held)
                self._scrap(mo, rejected, damaged)
                self._require_batch_stock(mo, good)
                if good:
                    move = request.env['stock.move'].create({
                        'company_id': mo.company_id.id, 'product_id': mo.product_id.id,
                        'product_uom': mo.product_uom_id.id, 'product_uom_qty': good,
                        'location_id': mo.location_dest_id.id, 'location_dest_id': warehouse.lot_stock_id.id,
                        'origin': mo.name,
                        'move_orig_ids': [Command.set(mo.move_finished_ids.filtered(
                            lambda m: m.state == 'done' and m.product_id == mo.product_id).ids)],
                    })
                    move._action_confirm(merge=False)
                    # Native chained assignment restricts the reservation to
                    # the finished move's lot/location, not the variant pool.
                    move._action_assign()
                    if (move.product_uom.compare(move.quantity, good) != 0
                            or any(ml.lot_id != mo.sat_batch_lot_id or ml.location_id != mo.location_dest_id
                                   for ml in move.move_line_ids)):
                        raise ValidationError('Not enough unreserved stock in this production lot.')
                    move.picked = True
                    move._action_done(cancel_backorder=True)
                    if move.state != 'done' or move.product_uom.compare(move.quantity, good) != 0:
                        raise ValidationError('Release did not reconcile.')
                    if any(str(warehouse.lot_stock_id.id) not in ml.location_dest_id.parent_path.split('/')
                           for ml in move.move_line_ids):
                        raise ValidationError('Release must arrive in saleable stock.')
                    if any(ml.lot_id != mo.sat_batch_lot_id for ml in move.move_line_ids):
                        raise ValidationError('Release must preserve the batch lot.')
                    mo._sat_write_release({'sat_release_move_id': move.id})
                self._require_batch_stock(mo, 0)
                result = batch_data(mo)
            return json_response(result)
        except AccessError:
            return failure('Manufacturing manager permission is required.', 403)
        except (UserError, ValidationError) as exc:
            return failure(str(exc), 400)


    @http.route('/sat/api/production/damage-locations/<int:batch_id>', type='http', auth='user', methods=['GET'])
    def damage_locations(self, batch_id):
        require_production(manager=True)
        env = request.env
        mo = current_record('mrp.production', batch_id, 'Production batch')
        if not mo.sat_production_key or not mo.sat_release_at or not mo.sat_batch_lot_id:
            raise BadRequest('Select a released batch.')
        root = mo.sat_warehouse_id.lot_stock_id
        quants = env['stock.quant'].search([
            ('company_id', '=', env.company.id), ('product_id', '=', mo.product_id.id),
            ('lot_id', '=', mo.sat_batch_lot_id.id), ('owner_id', '=', False),
            ('location_id', 'child_of', root.id), ('location_id.usage', '=', 'internal'),
        ], order='id', limit=1001)
        if len(quants) > 1000:
            raise BadRequest('Too many batch stock locations for this view.')
        sources = {}
        for q in quants:
            key = (q.location_id.id, q.package_id.id or 0)
            row = sources.setdefault(key, {'locationId': key[0], 'packageId': key[1],
                'name': q.location_id.complete_name + (' / ' + q.package_id.display_name if q.package_id else ''),
                'available': 0})
            row['available'] += q.quantity - q.reserved_quantity
        return json_response({'rows': [r for r in sources.values() if r['available'] > 0]})

    @http.route('/sat/api/production/damage', type='http', auth='user', methods=['POST'], csrf=True)
    def damage(self, payload=None, scope=None, **kwargs):
        require_production(manager=True)
        env = request.env
        try:
            if not isinstance(payload, str) or len(payload) > 2000:
                raise ValueError()
            data = json.loads(payload)
            key = str(UUID(data['requestKey']))
            signature = hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()
        except (ValueError, TypeError, KeyError, AttributeError):
            return failure('Invalid damage request.', 400)
        if scope != production_scope() or data.get('companyId') != env.company.id or data.get('userId') != env.uid:
            return failure('Sign in to the original company and user before retrying.', 409)
        receipt = {'requestKey': key, 'scope': scope}
        try:
            with env.cr.savepoint():
                mo = current_record('mrp.production', data.get('batchId'), 'Production batch')
                if not mo.sat_production_key or not mo.sat_release_at or mo.state != 'done':
                    raise BadRequest('Select a released production batch.')
                mo.check_access('write')
                if mo.try_lock_for_update() != mo:
                    raise Conflict('Batch is being updated. Retry the same request.')
                mo.invalidate_recordset()
                scraps = env['stock.scrap']
                previous = scraps.search([('company_id', '=', env.company.id),
                                          ('sat_damage_key', '=', key)], limit=1)
                if previous:
                    if previous.sat_damage_hash != signature or previous.sat_damage_batch_id != mo or previous.state != 'done':
                        raise Conflict('Damage request key already used with different data.')
                    return json_response(dict(batch_data(mo), recorded=True, **receipt))
                loss = quantity(data.get('quantity'), 'damaged pieces', integer=True)
                if not loss or loss > mo.product_qty - mo.sat_rejected - mo.sat_damaged:
                    raise BadRequest('Damage must be positive and cannot exceed net good pieces.')
                product, lot = mo.product_id, mo.sat_batch_lot_id
                root = mo.sat_warehouse_id.lot_stock_id
                location = root
                if 'locationId' in data:
                    location = current_record('stock.location', data['locationId'], 'Damage location')
                    if location.usage != 'internal' or str(root.id) not in location.parent_path.split('/'):
                        raise BadRequest('Select a location in the original saleable warehouse.')
                package = env['stock.package']
                if data.get('packageId'):
                    package = current_record('stock.package', data['packageId'], 'Stock package')
                    if package.location_id != location:
                        raise BadRequest('The selected package is not in this location.')
                if not lot or lot.product_id != product or lot.company_id != env.company or product.tracking != 'lot':
                    raise ValidationError('Batch lot is missing or inconsistent.')
                product.check_access('read')
                if product.try_lock_for_update() != product:
                    raise Conflict('Stock is being updated. Retry the same request.')
                quants = env['stock.quant'].search([
                    ('company_id', '=', env.company.id), ('product_id', '=', product.id),
                    ('location_id', '=', location.id), ('lot_id', '=', lot.id),
                    ('owner_id', '=', False), ('package_id', '=', package.id or False)], order='id')
                if quants.try_lock_for_update() != quants:
                    raise Conflict('Stock is being updated. Retry the same request.')
                available = env['stock.quant']._get_available_quantity(product, location, lot_id=lot, package_id=package, strict=True)
                if product.uom_id.compare(available, loss) < 0:
                    raise ValidationError('Not enough unreserved pieces of this lot at the warehouse stock location.')
                scrap = scraps._sat_create_damage({
                    'company_id': env.company.id, 'product_id': product.id,
                    'product_uom_id': mo.product_uom_id.id, 'scrap_qty': loss,
                    'location_id': location.id, 'origin': mo.name, 'lot_id': lot.id, 'package_id': package.id or False,
                    'should_replenish': False, 'sat_damage_key': key,
                    'sat_damage_hash': signature, 'sat_damage_batch_id': mo.id,
                })
                scrap.action_validate()
                if scrap.state != 'done' or any(line.lot_id != lot for line in scrap.move_ids.move_line_ids):
                    raise ValidationError('Damage did not reconcile to the original batch lot.')
                remaining = env['stock.quant']._get_available_quantity(product, location, lot_id=lot, package_id=package, strict=True)
                if product.uom_id.compare(remaining, available - loss) != 0:
                    raise ValidationError('Damage did not reconcile to available stock.')
                mo._sat_write_release({'sat_damaged': mo.sat_damaged + loss})
                result = dict(batch_data(mo), recorded=True, **receipt)
            return json_response(result)
        except AccessError:
            return failure('Manufacturing manager and native inventory permission are required.', 403)
        except Conflict as exc:
            return failure(exc.description, exc.code)
        except (BadRequest, NotFound) as exc:
            return failure(exc.description, exc.code, recorded=False, **receipt)
        except (UserError, ValidationError) as exc:
            return failure(str(exc), 400, recorded=False, **receipt)
        except IntegrityError as exc:
            if exc.diag.constraint_name and 'sat_damage_unique' in exc.diag.constraint_name:
                return failure('Damage request is being recorded. Retry the same key.', 409)
            raise


    @http.route('/sat/api/production/material-transfers', type='http', auth='user', methods=['GET'])
    def material_transfers(self, warehouse_id=None, page='1'):
        require_production()
        env = request.env
        warehouse = current_record('stock.warehouse', warehouse_id, 'Warehouse')
        page = parse_positive(page, 'page', maximum=10000)
        stage = warehouse.sat_material_stage_id
        if stage:
            warehouse._sat_check_material_stage()
        products = env['product.product']
        domain = [('company_id', 'in', [False, env.company.id]), ('sat_raw_material', '=', True),
                  ('is_storable', '=', True), ('tracking', '=', 'none')]
        def free(product, location):
            return env['stock.quant']._get_available_quantity(product, location, strict=True)
        moves = env['stock.move'].search([
            ('company_id', '=', env.company.id), ('sat_material_key', '!=', False),
            ('sat_material_warehouse_id', '=', warehouse.id), ('state', '=', 'done'),
        ], order='id desc', limit=51, offset=(page - 1) * 50)
        return json_response({
            'configured': bool(stage), 'stage': stage.display_name or '',
            'materials': [{'id': p.id, 'name': p.display_name, 'unit': p.uom_id.name,
                           'stock': free(p, warehouse.lot_stock_id), 'staged': free(p, stage)}
                          for p in products.search(domain, order='name,id', limit=500)] if stage else [],
            'rows': [{'id': m.id, 'name': m.product_id.display_name, 'date': str(m.date),
                      'direction': m.sat_material_direction, 'quantity': m.quantity,
                      'unit': m.product_uom.name, 'employee': m.sat_material_employee_id.name,
                      'reference': m.origin or ''} for m in moves[:50]],
            'more': len(moves) > 50,
        })

    @http.route('/sat/api/production/material-transfer', type='http', auth='user', methods=['POST'], csrf=True)
    def material_transfer(self, payload=None, scope=None, **kwargs):
        require_production()
        env = request.env
        try:
            if not isinstance(payload, str) or len(payload) > 4000:
                raise ValueError()
            data = json.loads(payload)
            if not isinstance(data, dict) or data.get('kind') != 'material-transfer':
                raise ValueError()
            key = str(UUID(data['requestKey']))
            signature = hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()
        except (ValueError, TypeError, KeyError, AttributeError):
            return failure('Invalid material transfer request.', 400)
        if scope != production_scope() or data.get('companyId') != env.company.id or data.get('userId') != env.uid:
            return failure('Sign in to the original company and user before retrying.', 409)
        receipt = {'requestKey': key, 'scope': scope}
        try:
            with env.cr.savepoint():
                moves = env['stock.move']
                previous = moves.search([('company_id', '=', env.company.id), ('sat_material_key', '=', key)], limit=1)
                if previous:
                    if previous.sat_material_hash != signature or previous.state != 'done':
                        raise Conflict('Request key already used with different data.')
                    return json_response(dict(receipt, id=previous.id, name=previous.origin, recorded=True))
                warehouse = current_record('stock.warehouse', data.get('warehouseId'), 'Warehouse')
                product = current_record('product.product', data.get('productId'), 'Material', shared=True)
                employee = current_record('hr.employee.public', data.get('employeeId'), 'Employee')
                if not product.sat_raw_material or not product.is_storable or product.tracking != 'none':
                    raise BadRequest('Select an untracked stockable raw material.')
                direction = data.get('direction')
                qty = quantity(data.get('quantity'), 'material quantity')
                if direction not in ('issue', 'return') or qty <= 0 or abs(product.uom_id.round(qty) - qty) > 1e-8:
                    raise BadRequest('Enter a positive material quantity in the configured unit.')
                stage = warehouse._sat_check_material_stage()
                source, dest = (warehouse.lot_stock_id, stage) if direction == 'issue' else (stage, warehouse.lot_stock_id)
                product.check_access('read')
                if product.try_lock_for_update() != product:
                    raise Conflict('Material is being used by another request. Retry.')
                quant = env['stock.quant']
                quants = quant.search([
                    ('company_id', '=', env.company.id), ('product_id', '=', product.id),
                    ('location_id', 'in', (source | dest).ids),
                ], order='id')
                if quants.try_lock_for_update() != quants:
                    raise Conflict('Material stock is being updated. Retry.')
                before = quant._get_available_quantity(product, source, strict=True)
                after = quant._get_available_quantity(product, dest, strict=True)
                if product.uom_id.compare(before, qty) < 0:
                    raise ValidationError('Insufficient unreserved material at the selected source.')
                ref = 'Material %s %s' % (direction, key)
                move = moves._sat_create_material_transfer({
                    'company_id': env.company.id, 'product_id': product.id,
                    'product_uom': product.uom_id.id, 'product_uom_qty': qty,
                    'location_id': source.id, 'location_dest_id': dest.id, 'origin': ref,
                    'sat_material_key': key, 'sat_material_hash': signature,
                    'sat_material_direction': direction, 'sat_material_warehouse_id': warehouse.id,
                    'sat_material_employee_id': employee.id,
                })
                move._action_confirm(merge=False)
                reserved = move._update_reserved_quantity(qty, source, strict=True)
                if (product.uom_id.compare(reserved, qty) != 0 or product.uom_id.compare(move.quantity, qty) != 0
                        or any(line.location_id != source or line.location_dest_id != dest or line.lot_id
                               or line.package_id or line.owner_id for line in move.move_line_ids)):
                    raise ValidationError('Native reservation did not match the exact source and destination.')
                move.picked = True
                move._action_done(cancel_backorder=True)
                if (move.state != 'done' or product.uom_id.compare(move.quantity, qty) != 0
                        or product.uom_id.compare(quant._get_available_quantity(product, source, strict=True), before - qty) != 0
                        or product.uom_id.compare(quant._get_available_quantity(product, dest, strict=True), after + qty) != 0):
                    raise ValidationError('Material issue/return did not reconcile.')
                result = dict(receipt, id=move.id, name=ref, recorded=True)
            return json_response(result)
        except AccessError:
            return failure('Manufacturing and native inventory permissions are required.', 403)
        except Conflict as exc:
            return failure(exc.description, exc.code)
        except (BadRequest, NotFound) as exc:
            return failure(exc.description, exc.code, recorded=False, **receipt)
        except (UserError, ValidationError) as exc:
            return failure(str(exc), 400, recorded=False, **receipt)
        except IntegrityError as exc:
            if exc.diag.constraint_name and 'sat_material_unique' in exc.diag.constraint_name:
                return failure('Request is being recorded. Retry with the same key.', 409)
            raise
