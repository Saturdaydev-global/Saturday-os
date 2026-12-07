import hashlib
import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
from uuid import UUID

from odoo import Command, fields, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request, content_disposition
from odoo.tools import float_compare
from psycopg2.errors import UniqueViolation
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from .operations import json_response, template_domain


def require_sales():
    env = request.env
    if not all(env.user.has_group(group) for group in (
        'stock.group_stock_user', 'sales_team.group_sale_salesman',
        'account.group_account_invoice',
    )):
        raise Forbidden('Sales, inventory and invoicing access are required.')
    return env


def can_correct(env):
    return all(env.user.has_group(group) for group in (
        'sales_team.group_sale_manager', 'stock.group_stock_manager', 'account.group_account_manager'))


def positive(value):
    if type(value) is not int or not 0 < value <= 2_147_483_647:
        raise BadRequest('Invalid ID or quantity.')
    return value


def money(value, allow_zero=False):
    if not isinstance(value, str) or len(value) > 20:
        raise BadRequest('Invalid amount.')
    try:
        number = Decimal(value)
        if (not number.is_finite() or number < 0 or (not allow_zero and number == 0)
                or number > 1_000_000_000 or number != number.quantize(Decimal('0.01'))):
            raise BadRequest('Invalid amount.')
    except InvalidOperation:
        raise BadRequest('Invalid amount.')
    return float(number)


def label(value, maximum=120, required=True):
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise BadRequest('Invalid text.')
    return value.strip()


def request_scope():
    env = request.env
    return hashlib.sha256(json.dumps([env.cr.dbname, env.uid, env.company.id]).encode()).hexdigest()


def payload_and_key(payload):
    if not isinstance(payload, str) or len(payload) > 40000:
        raise BadRequest('Invalid request.')
    try:
        data = json.loads(payload)
        key = str(UUID(data['key']))
        scope = data.pop('scope')
        if scope != request_scope():
            raise Forbidden('Sign in to the original sales account and company.')
        fingerprint = hashlib.sha256(json.dumps(
            [request.env.uid, data], sort_keys=True, allow_nan=False).encode()).hexdigest()
    except (ValueError, KeyError, TypeError, AttributeError):
        raise BadRequest('Invalid request key or data.')
    if not isinstance(data, dict):
        raise BadRequest('Invalid request.')
    return data, key, fingerprint


def existing(model, key, fingerprint):
    record = model.search([
        ('company_id', '=', request.env.company.id), ('sat_sale_key', '=', key)], limit=1)
    if record and record.sat_sale_hash != fingerprint:
        raise Conflict('Request key already used with different data.')
    return record


def find(model, record_id, domain):
    record = request.env[model].search([('id', '=', positive(record_id))] + domain, limit=1)
    if not record:
        raise NotFound('Record not found.')
    return record


def company_domain():
    return [('company_id', '=', request.env.company.id)]


def order_for(record_id):
    return find('sale.order', record_id, company_domain() + [('sat_sale_key', '!=', False)])


def invoice_for(order):
    invoices = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state == 'posted')
    if len(invoices) != 1:
        raise Conflict('This order does not have exactly one posted bill. Use Management.')
    invoice = invoices.with_env(request.env)
    invoice.check_access('read')
    return invoice


def outgoing(order):
    return order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and not p.return_id)


def fully_reserved(order):
    pickings = outgoing(order)
    moves = pickings.move_ids.filtered(lambda m: m.state != 'cancel')
    if not pickings or not moves or any(p.state != 'assigned' for p in pickings):
        return False
    if any(m.state != 'assigned' or float_compare(
            m.quantity, m.product_uom_qty, precision_rounding=m.product_uom.rounding) != 0
           for m in moves):
        return False
    # Native reservations must identify the actual lot for tracked stock.
    if any(line.product_id.tracking == 'lot' and line.quantity and not line.lot_id
           for line in moves.move_line_ids):
        return False
    # Require every ordered unit to be covered by the actual outgoing stock moves.
    for line in order.order_line:
        matching = moves.filtered(lambda m: m.sale_line_id == line)
        quantity = sum(m.product_uom._compute_quantity(m.quantity, line.product_uom_id)
                       for m in matching)
        if float_compare(quantity, line.product_uom_qty,
                         precision_rounding=line.product_uom_id.rounding) != 0:
            return False
    return True


def summary(order):
    invoice = invoice_for(order)
    pickings = outgoing(order)
    if order.sat_correction_key:
        fulfillment = 'returned' if order.sat_return_done else 'corrected'
    elif order.state == 'cancel':
        fulfillment = 'cancelled'
    elif pickings and all(p.state == 'done' for p in pickings):
        fulfillment = 'dispatched'
    elif fully_reserved(order):
        fulfillment = 'reserved'
    else:
        fulfillment = 'not fully reserved'
    credits = invoice.reversal_move_ids.filtered(lambda m: m.move_type == 'out_refund' and m.state == 'posted')
    credits.check_access('read')
    credit = order.sat_credit_note_id
    if credit:
        credit.check_access('read')
    returned = sum(m.quantity for m in pickings.move_ids.returned_move_ids.filtered(lambda m: m.state == 'done'))
    if not order.sat_correction_key and fulfillment == 'dispatched' and returned:
        delivered = sum(m.quantity for m in pickings.move_ids.filtered(lambda m: m.state == 'done'))
        fulfillment = 'returned' if returned == delivered else 'partially returned'
    return {
        'credits': [{'id': c.id, 'name': c.name, 'total': c.amount_total, 'outstanding': c.amount_residual} for c in credits],
        'creditNote': credit.name if credit else None,
        'creditOutstanding': credit.amount_residual if credit else None,
        'id': order.id, 'number': order.name, 'customer': order.partner_id.name,
        'date': str(order.date_order), 'fulfillment': fulfillment,
        'invoiceId': invoice.id, 'invoice': invoice.name,
        'total': invoice.amount_total, 'outstanding': invoice.amount_residual,
        'paymentState': invoice.payment_state, 'currency': invoice.currency_id.name,
    }


def methods(direction='inbound'):
    return request.env['account.payment.method.line'].search([
        ('journal_id.company_id', '=', request.env.company.id),
        ('journal_id.type', 'in', ['cash', 'bank']),
        ('payment_type', '=', direction), ('payment_account_id', '!=', False),
        ('journal_id.currency_id', 'in', [False, request.env.company.currency_id.id]),
    ], order='id')


def lock(record):
    record.check_access('write')
    if record.try_lock_for_update() != record:
        raise Conflict('Another request is processing this record. Retry.')
    record.invalidate_recordset()


def mutation(action, payload):
    require_sales()
    key = None
    try:
        # A handled validation or duplicate-key error must roll back every native write.
        with request.env.cr.savepoint():
            data, key, fingerprint = payload_and_key(payload)
            result = action(data, key, fingerprint)
        return json_response(dict(result, requestKey=key, scope=request_scope(), outcome='committed'))
    except AccessError:
        raise Forbidden('You do not have permission for this operation.')
    except UserError as error:
        return rejected(str(error), 400, key)
    except UniqueViolation:
        return rejected('Duplicate request is being processed. Retry with the same key.', 409, key, retry=True)
    except (BadRequest, Conflict, NotFound, Forbidden) as error:
        # The savepoint rolled back this attempt. This is not proof that a previous
        # unknown attempt did not commit; the client retains recovered intents.
        return rejected(error.description, error.code, key,
                        retry=error.code in (403, 404) or 'Retry.' in error.description
                        or 'Request key already used' in error.description)


def rejected(message, status, key, retry=False):
    return request.make_json_response({
        'error': message, 'retry': retry, 'requestKey': key,
        'scope': request_scope(), 'outcome': 'unknown' if retry or not key else 'rolled_back',
    }, status=status, headers=[('Cache-Control', 'no-store')])


class SaturdaySales(http.Controller):
    @http.route('/sat/api/sales/options', type='http', auth='user', methods=['GET'])
    def options(self, customer='', page='1'):
        env = require_sales()
        if env.company.currency_id.name != 'LKR':
            raise BadRequest('Configure company currency as LKR in Management.')
        try:
            offset = (positive(int(page)) - 1) * 50
        except (ValueError, TypeError):
            raise BadRequest('Invalid page.')
        partners = env['res.partner'].search([
            ('company_id', 'in', [False, env.company.id]), ('name', 'ilike', label(customer, required=False)),
            ('type', '=', 'contact'),
        ], order='name,id', offset=offset, limit=51)
        return json_response({
            'csrf': request.csrf_token(), 'scope': request_scope(), 'canEditPrice': env.user.has_group('sales_team.group_sale_manager'),
            'canCreateCustomer': env['res.partner'].has_access('create'),
            'canCorrect': can_correct(env),
            'customers': [{'id': p.id, 'name': p.name} for p in partners[:50]],
            'moreCustomers': len(partners) > 50,
            'methods': [{'id': m.id, 'name': m.display_name} for m in methods()],
            'refundMethods': [{'id': m.id, 'name': m.display_name} for m in methods('outbound')] if can_correct(env) else [],
        })

    @http.route('/sat/api/sales/products', type='http', auth='user', methods=['GET'])
    def products(self, warehouse_id=None, template_id=None, values=''):
        env = require_sales()
        try:
            warehouse = find('stock.warehouse', int(warehouse_id), company_domain())
            template = find('product.template', int(template_id), template_domain())
            selected = {positive(int(v)) for v in values.split(',')} if values else set()
        except (ValueError, TypeError):
            raise BadRequest('Invalid product filter.')
        lines = template.attribute_line_ids.filtered(lambda l: l.attribute_id.create_variant != 'no_variant')
        if not selected <= set(lines.value_ids.ids) or any(
                len(selected.intersection(line.value_ids.ids)) > 1 for line in lines):
            raise BadRequest('Invalid attribute selection.')
        domain = [('product_tmpl_id', '=', template.id), ('tracking', 'in', ['none', 'lot']), ('invoice_policy', '=', 'order')]
        for value in selected:
            domain.append(('product_template_attribute_value_ids', 'any', [('product_attribute_value_id', '=', value)]))
        products = env['product.product'].with_context(location=warehouse.lot_stock_id.id).search(
            domain, order='id', limit=51)
        return json_response({'rows': [
            {'id': p.id, 'name': p.display_name, 'available': p.free_qty, 'unit': p.uom_id.name,
             'price': p.lst_price} for p in products[:50]], 'more': len(products) > 50})

    @http.route('/sat/api/sales/history', type='http', auth='user', methods=['GET'])
    def history(self, page='1', day=''):
        env = require_sales()
        try:
            offset = (positive(int(page)) - 1) * 25
        except (ValueError, TypeError):
            raise BadRequest('Invalid page.')
        domain = company_domain() + [('sat_sale_key', '!=', False)]
        if day:
            try:
                local_day = date.fromisoformat(day)
                zone = ZoneInfo('Asia/Colombo')
                utc = ZoneInfo('UTC')
                start = datetime.combine(local_day, time.min, zone).astimezone(utc).replace(tzinfo=None)
                end = datetime.combine(local_day + timedelta(days=1), time.min, zone).astimezone(utc).replace(tzinfo=None)
            except (ValueError, OverflowError):
                raise BadRequest('Invalid report date.')
            domain += [('date_order', '>=', start), ('date_order', '<', end)]
        orders = env['sale.order'].search(domain, order='id desc', offset=offset, limit=26)
        return json_response({'rows': [summary(o) for o in orders[:25]], 'more': len(orders) > 25})

    @http.route('/sat/api/sales/order/<int:order_id>', type='http', auth='user', methods=['GET'])
    def order(self, order_id):
        require_sales()
        return json_response(summary(order_for(order_id)))

    @http.route('/sat/api/sales/payments/<int:order_id>', type='http', auth='user', methods=['GET'])
    def payments(self, order_id, page='1'):
        env = require_sales()
        invoice = invoice_for(order_for(order_id))
        documents = invoice | invoice.reversal_move_ids.filtered(lambda m: m.move_type == 'out_refund' and m.state == 'posted')
        documents.check_access('read')
        try:
            offset = (positive(int(page)) - 1) * 25
        except (ValueError, TypeError):
            raise BadRequest('Invalid page.')
        reconciled = request.env['account.payment']
        for document in documents:
            reconciled |= document._get_reconciled_payments()
        linked = documents.matched_payment_ids | reconciled
        payments = env['account.payment'].search(company_domain() + [('id', 'in', linked.ids)],
                                                 order='date desc,id desc', offset=offset, limit=26)
        return json_response({'rows': [
            {'id': p.id, 'date': str(p.date), 'name': p.name or '', 'reference': p.memo or '',
             'amount': p.amount, 'currency': p.currency_id.name, 'method': p.payment_method_line_id.name,
             'journal': p.journal_id.name, 'state': p.state, 'direction': p.payment_type, 'reconciled': p in reconciled}
            for p in payments[:25]], 'more': len(payments) > 25})

    @http.route('/sat/api/sales/bill/<int:order_id>', type='http', auth='user', methods=['GET'])
    def bill(self, order_id, download='0'):
        env = require_sales()
        invoice = invoice_for(order_for(order_id))
        pdf, _ = env['ir.actions.report']._render_qweb_pdf('account.account_invoices', res_ids=invoice.ids)
        disposition = content_disposition(invoice.name.replace('/', '-') + '.pdf',
                                          'attachment' if download == '1' else 'inline')
        return request.make_response(pdf, headers=[
            ('Content-Type', 'application/pdf'), ('Content-Disposition', disposition),
            ('Cache-Control', 'no-store')])

    @http.route('/sat/api/sales/generate', type='http', auth='user', methods=['POST'])
    def generate(self, payload=None):
        return mutation(self._generate, payload)

    def _generate(self, data, key, fingerprint):
        env = request.env
        order_model = env['sale.order']
        previous = existing(order_model, key, fingerprint)
        if previous:
            return summary(previous)
        if env.company.currency_id.name != 'LKR':
            raise BadRequest('Configure company currency as LKR.')
        env['account.move'].check_access('create')
        warehouse = find('stock.warehouse', data.get('warehouseId'), company_domain())
        if warehouse.delivery_steps != 'ship_only':
            raise BadRequest('Use a one-step delivery warehouse for simple billing.')
        if data.get('customerId'):
            partner = find('res.partner', data['customerId'], [
                ('company_id', 'in', [False, env.company.id]), ('type', '=', 'contact')])
        else:
            partner = env['res.partner'].create({
                'name': label(data.get('customerName')), 'company_id': env.company.id,
                'customer_rank': 1,
            })
        items = data.get('items')
        if not isinstance(items, list) or not 1 <= len(items) <= 100:
            raise BadRequest('Add between 1 and 100 products.')
        lines = []
        overrides = []
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                raise BadRequest('Invalid product row.')
            product = find('product.product', item.get('productId'), template_domain() + [
                ('tracking', 'in', ['none', 'lot']), ('invoice_policy', '=', 'order')])
            if product.id in seen:
                raise BadRequest('Combine duplicate product rows.')
            seen.add(product.id)
            qty = positive(item.get('quantity'))
            price = item.get('price')
            if price is not None and not env.user.has_group('sales_team.group_sale_manager'):
                raise Forbidden('Only sales managers may change prices.')
            overrides.append(money(price, allow_zero=True) if price is not None else None)
            lines.append(Command.create({'product_id': product.id, 'product_uom_qty': qty,
                                         'product_uom_id': product.uom_id.id}))
        # Lock selected products and existing saleable quants before native reservation.
        # The quant locks also force a retry rather than using a stale snapshot.
        products = env['product.product'].browse(sorted(seen))
        products.check_access('read')
        if products.try_lock_for_update() != products:
            raise Conflict('Stock is being reserved by another request. Retry.')
        quants = env['stock.quant'].search(company_domain() + [
            ('product_id', 'in', products.ids), ('location_id', 'child_of', warehouse.lot_stock_id.id)], order='id')
        if quants.try_lock_for_update() != quants:
            raise Conflict('Stock is being updated by another request. Retry.')
        order = order_model.create({
            'partner_id': partner.id, 'warehouse_id': warehouse.id, 'company_id': env.company.id,
            'user_id': env.uid, 'order_line': lines,
        })
        order._sat_set_request(key, fingerprint)
        if order.currency_id.name != 'LKR':
            raise BadRequest('Customer pricelist must use LKR.')
        for line, price in zip(order.order_line, overrides):
            if price is not None:
                line.write({'price_unit': price, 'discount': 0})
        order.action_confirm()
        pickings = order.picking_ids
        if not pickings or any(p.picking_type_code != 'outgoing' or
                not p.location_id.parent_path.startswith(warehouse.lot_stock_id.parent_path)
                for p in pickings):
            raise BadRequest('Only direct deliveries from saleable stock are supported.')
        if any(m.procure_method != 'make_to_stock' for m in pickings.move_ids):
            raise BadRequest('Make-to-order products are not supported for immediate billing.')
        pending = pickings.filtered(lambda p: p.state not in ('assigned', 'done', 'cancel'))
        if pending:
            pending.action_assign()
        if not fully_reserved(order):
            raise Conflict('Not enough stock to reserve this order. No bill was generated.')
        invoice = order._create_invoices().with_env(env)
        if len(invoice) != 1:
            raise UserError('Expected exactly one invoice.')
        invoice.action_post()
        if invoice.state != 'posted' or invoice.currency_id.compare_amounts(
                invoice.amount_total, order.amount_total) != 0:
            raise UserError('Invoice posting or total verification failed.')
        return summary(order)

    @http.route('/sat/api/sales/dispatch', type='http', auth='user', methods=['POST'])
    def dispatch(self, payload=None):
        return mutation(self._dispatch, payload)

    def _dispatch(self, data, key, fingerprint):
        order = order_for(data.get('orderId'))
        lock(order)
        if order.state == 'cancel':
            raise Conflict('Cancelled orders cannot be dispatched.')
        pickings = outgoing(order)
        if pickings and all(p.state == 'done' for p in pickings):
            return summary(order)
        for picking in pickings:
            lock(picking)
        if not fully_reserved(order):
            raise Conflict('Order is not fully reserved. Use Management to resolve stock.')
        for picking in pickings:
            picking.button_validate()
            if picking.state != 'done':
                raise Conflict('Delivery requires additional stock processing in Management.')
        return summary(order)

    @http.route('/sat/api/sales/cancel', type='http', auth='user', methods=['POST'])
    def cancel(self, payload=None):
        return mutation(self._cancel, payload)

    def _cancel(self, data, key, fingerprint):
        order = order_for(data.get('orderId'))
        lock(order)
        if order.state == 'cancel':
            return summary(order)
        invoice = invoice_for(order)
        lock(invoice)
        if (any(p.state == 'done' for p in order.picking_ids)
                or invoice.payment_state != 'not_paid' or invoice.matched_payment_ids
                or invoice.currency_id.compare_amounts(invoice.amount_residual, invoice.amount_total) != 0):
            raise Conflict('Paid or dispatched orders require a managed return or credit note.')
        if order.locked:
            order.action_unlock()
        order.action_cancel()
        invoice._reverse_moves(cancel=True)
        if order.state != 'cancel' or any(p.state != 'cancel' for p in order.picking_ids):
            raise UserError('Cancellation did not release all deliveries.')
        return summary(order)

    @http.route('/sat/api/sales/payment', type='http', auth='user', methods=['POST'])
    def payment(self, payload=None):
        return mutation(self._payment, payload)

    def _payment(self, data, key, fingerprint):
        env = request.env
        order = order_for(data.get('orderId'))
        lock(order)
        invoice = invoice_for(order)
        lock(invoice)
        previous = existing(env['account.payment'], key, fingerprint)
        if previous:
            return summary(order)
        if order.state == 'cancel' or invoice.payment_state in ('paid', 'reversed', 'blocked'):
            raise Conflict('This invoice cannot accept a payment.')
        amount = money(data.get('amount'))
        if invoice.currency_id.compare_amounts(amount, invoice.amount_residual) > 0:
            raise BadRequest('Payment exceeds outstanding balance.')
        method = methods().filtered(lambda m: m.id == positive(data.get('methodId')))
        if len(method) != 1:
            raise BadRequest('Select a configured inbound payment method.')
        reference = label(data.get('reference', ''), required=False)
        wizard = env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids).create({
                'journal_id': method.journal_id.id, 'payment_method_line_id': method.id,
                'amount': amount, 'payment_difference_handling': 'open',
                'communication': reference or invoice.name,
            })
        if not wizard.can_edit_wizard or method not in wizard.available_payment_method_line_ids:
            raise UserError('Payment requires additional accounting configuration.')
        balance = invoice.amount_residual
        payments = wizard._create_payments().with_env(env)
        if len(payments) != 1 or payments.currency_id != invoice.currency_id:
            raise UserError('Expected one payment in the invoice currency.')
        payments._sat_set_request(key, fingerprint)
        if invoice.currency_id.compare_amounts(invoice.amount_residual, balance - amount) != 0:
            raise UserError('Payment did not reconcile. Check the configured outstanding account.')
        return summary(order)


    @http.route('/sat/api/sales/correct', type='http', auth='user', methods=['POST'])
    def correct(self, payload=None):
        return mutation(self._correct, payload)

    def _correct(self, data, key, fingerprint):
        env = request.env
        if not can_correct(env):
            raise Forbidden('Sales, inventory and accounting manager permissions are required.')
        order = order_for(data.get('orderId'))
        lock(order)
        invoice = invoice_for(order)
        lock(invoice)
        previous = env['sale.order'].search(company_domain() + [('sat_correction_key', '=', key)], limit=1)
        if previous:
            if previous != order or previous.sat_correction_hash != fingerprint:
                raise Conflict('Request key already used with different data.')
            return summary(previous)
        if order.state != 'sale' or order.sat_correction_key or invoice.reversal_move_ids.filtered(lambda m: m.state != 'cancel'):
            raise Conflict('Order already cancelled or corrected. Review its native documents.')
        reason = label(data.get('reason'), maximum=120)
        pickings = outgoing(order)
        if not pickings or any(p.state not in ('done', 'assigned') for p in pickings):
            raise Conflict('Only fully reserved or fully dispatched orders can be corrected here.')
        for picking in pickings.sorted('id'):
            lock(picking)
        dispatched = all(p.state == 'done' for p in pickings)
        if not dispatched and not fully_reserved(order):
            raise Conflict('Order is not fully reserved. Review native transfers.')
        if dispatched and data.get('goodsReturned') is not True:
            raise BadRequest('Confirm all delivered goods have physically returned in saleable condition.')
        if not dispatched and data.get('goodsReturned') is not False:
            raise BadRequest('This order has not been dispatched.')
        if dispatched:
            self._return_all(order, pickings)
        if order.locked:
            order.action_unlock()
        order.action_cancel()
        if order.state != 'cancel' or any(p.state not in ('done', 'cancel') for p in pickings):
            raise UserError('Order correction did not release reservations.')
        day = fields.Date.context_today(invoice.with_context(tz='Asia/Colombo'))
        credit = invoice._reverse_moves([{
            'ref': 'Reversal of %s: %s' % (invoice.name, reason),
            'date': day, 'invoice_date': day, 'invoice_date_due': day,
        }], cancel=False)
        credit.action_post()
        if credit.state != 'posted' or credit.move_type != 'out_refund' or credit.reversed_entry_id != invoice:
            raise UserError('Native credit note did not post.')
        if invoice.currency_id.compare_amounts(credit.amount_total, invoice.amount_total) != 0:
            raise UserError('Credit note does not match the original invoice total.')
        # Reconcile the remaining receivable without undoing posted payments.
        # Amounts already paid remain a customer credit, not an automatic refund.
        lines = (invoice.line_ids | credit.line_ids).filtered(
            lambda line: line.account_id.account_type == 'asset_receivable' and not line.reconciled)
        if invoice.amount_residual:
            for account in lines.account_id:
                matching = lines.filtered(lambda line: line.account_id == account)
                if len(matching) > 1:
                    matching.reconcile()
        if not invoice.currency_id.is_zero(invoice.amount_residual):
            raise UserError('Credit note did not reconcile the outstanding invoice.')
        order._sat_set_correction(key, fingerprint, credit, dispatched)
        return summary(order)

    def _return_all(self, order, pickings):
        env = request.env
        products = pickings.move_ids.product_id.sorted('id')
        if products.try_lock_for_update() != products:
            raise Conflict('Stock is being updated. Retry.')
        for picking in pickings:
            moves = picking.move_ids.filtered(lambda m: m.state != 'cancel')
            if (not moves or any(m.state != 'done' or m.returned_move_ids.filtered(lambda ret: ret.state != 'cancel')
                                 for m in moves)
                    or any(line.package_id or line.result_package_id or line.owner_id for line in moves.move_line_ids)):
                raise Conflict('Existing or specialized returns must be reconciled before full correction.')
            wizard = env['stock.return.picking'].create({'picking_id': picking.id})
            action = wizard.action_create_returns_all()
            returned = env['stock.picking'].browse(action['res_id'])
            if returned.return_id != picking or returned.location_dest_id != order.warehouse_id.lot_stock_id:
                raise UserError('Configure a direct native return to the warehouse stock location.')
            for move in returned.move_ids:
                original = move.origin_returned_move_id
                if original not in moves or move.product_id != original.product_id:
                    raise UserError('Return move does not match the original delivery.')
                if original.product_uom.compare(move.product_uom_qty, original.quantity) != 0:
                    raise UserError('Return quantity does not match the original delivery.')
                move.move_line_ids.unlink()
                for line in original.move_line_ids:
                    if line.quantity <= 0:
                        continue
                    if line.product_id.tracking == 'lot' and not line.lot_id:
                        raise UserError('Original delivered lot is missing.')
                    env['stock.move.line'].create({
                        'move_id': move.id, 'picking_id': returned.id,
                        'company_id': env.company.id, 'product_id': line.product_id.id,
                        'product_uom_id': line.product_uom_id.id, 'quantity': line.quantity,
                        'lot_id': line.lot_id.id, 'location_id': returned.location_id.id,
                        'location_dest_id': returned.location_dest_id.id,
                    })
                if move.product_uom.compare(move.quantity, original.quantity) != 0:
                    raise UserError('Return quantities did not reconcile.')
                move.picked = True
            if returned.move_ids.origin_returned_move_id != moves:
                raise UserError('Return did not cover the original delivery.')
            returned.button_validate()
            if returned.state != 'done':
                raise UserError('Native stock return did not complete.')


    def _return_rows(self, order):
        pickings = outgoing(order)
        if order.state != 'sale' or order.sat_correction_key or not pickings or any(p.state != 'done' for p in pickings):
            raise Conflict('Select a dispatched order that has not been fully corrected.')
        rows = {}
        credited = {}
        for move in pickings.move_ids.filtered(lambda m: m.state == 'done'):
            if (move.product_uom != move.product_id.uom_id or move.product_id.tracking not in ('none', 'lot')
                    or any(line.package_id or line.result_package_id or line.owner_id or
                           line.product_uom_id != move.product_uom or
                           (move.product_id.tracking == 'lot' and not line.lot_id) for line in move.move_line_ids)):
                raise Conflict('This delivery uses specialized units, packages or owners. Review native transfers.')
            for line in move.move_line_ids:
                if line.quantity <= 0:
                    continue
                row_key = '%s:%s' % (move.id, line.lot_id.id or 0)
                row = rows.setdefault(row_key, {'key': row_key, 'moveId': move.id,
                    'productId': move.product_id.id, 'name': move.product_id.display_name,
                    'lotId': line.lot_id.id or 0, 'lot': line.lot_id.name or '', 'remaining': 0})
                row['remaining'] += line.quantity
            for returned in move.returned_move_ids.filtered(lambda m: m.state != 'cancel'):
                if returned.state != 'done' or returned.product_uom != move.product_uom:
                    raise Conflict('A prior native return is still pending. Complete it first.')
                for line in returned.move_line_ids:
                    row_key = '%s:%s' % (move.id, line.lot_id.id or 0)
                    if row_key not in rows or line.product_id != move.product_id or line.product_uom_id != move.product_uom:
                        raise Conflict('Prior return does not match the original delivery lots.')
                    rows[row_key]['remaining'] -= line.quantity
                    credited[move.product_id.id] = credited.get(move.product_id.id, 0) + line.quantity
        if any(row['remaining'] < 0 or not float(row['remaining']).is_integer() for row in rows.values()):
            raise Conflict('Existing returns or units require native inventory reconciliation.')
        invoice = invoice_for(order)
        credits = invoice.reversal_move_ids.filtered(lambda m: m.state != 'cancel')
        if any(c.state != 'posted' or c.move_type != 'out_refund' or not c.sat_return_key for c in credits):
            raise Conflict('An existing accounting correction must be reviewed before returning goods.')
        prior = {}
        for line in credits.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            prior[line.product_id.id] = prior.get(line.product_id.id, 0) + line.quantity
        if {k: v for k, v in prior.items() if v} != {k: v for k, v in credited.items() if v}:
            raise Conflict('Native return quantities do not match previously credited quantities.')
        return rows, credits

    @http.route('/sat/api/sales/returns/<int:order_id>', type='http', auth='user', methods=['GET'])
    def return_options(self, order_id):
        env = require_sales()
        if not can_correct(env):
            raise Forbidden('Manager permission is required.')
        rows, _ = self._return_rows(order_for(order_id))
        return json_response({'rows': [r for r in rows.values() if r['remaining'] > 0]})

    @http.route('/sat/api/sales/return', type='http', auth='user', methods=['POST'])
    def return_goods(self, payload=None):
        return mutation(self._return_goods, payload)

    def _return_goods(self, data, key, fingerprint):
        env = request.env
        if not can_correct(env):
            raise Forbidden('Sales, inventory and accounting manager permissions are required.')
        order = order_for(data.get('orderId'))
        lock(order)
        invoice = invoice_for(order)
        lock(invoice)
        previous = env['account.move'].search(company_domain() + [('sat_return_key', '=', key)], limit=1)
        if previous:
            if previous.sat_return_hash != fingerprint or previous.reversed_entry_id != invoice or previous.state != 'posted':
                raise Conflict('Request key already used with different data.')
            return summary(order)
        reason = label(data.get('reason'))
        if data.get('approveCredit') is not True:
            raise BadRequest('Confirm physical return and approval of credit at original invoice prices.')
        pickings = outgoing(order)
        for picking in pickings.sorted('id'):
            lock(picking)
        rows, credits = self._return_rows(order)
        items = data.get('items')
        if not isinstance(items, list) or not 1 <= len(items) <= 100:
            raise BadRequest('Select returned quantities.')
        quantities = {}
        by_product = {}
        for item in items:
            if not isinstance(item, dict):
                raise BadRequest('Invalid return line.')
            row_key = item.get('rowKey')
            if not isinstance(row_key, str) or row_key not in rows or row_key in quantities:
                raise BadRequest('Select distinct original delivery rows.')
            good, damaged = item.get('good'), item.get('damaged')
            if (type(good) is not int or type(damaged) is not int or min(good, damaged) < 0
                    or not 0 < good + damaged <= rows[row_key]['remaining']):
                raise BadRequest('Return quantities exceed the remaining delivered pieces.')
            quantities[row_key] = (good, damaged)
            pid = rows[row_key]['productId']
            by_product[pid] = by_product.get(pid, 0) + good + damaged
        invoice_lines = invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
        if (len(invoice_lines) != len(invoice_lines.product_id)
                or not set(by_product) <= set(invoice_lines.product_id.ids)
                or any(l.product_uom_id != l.product_id.uom_id for l in invoice_lines)):
            raise Conflict('Invoice lines do not match original stock units.')
        products = env['product.product'].browse(sorted(by_product))
        products.check_access('read')
        if products.try_lock_for_update() != products:
            raise Conflict('Stock is being updated. Retry.')
        location = order.warehouse_id.lot_stock_id
        quants = env['stock.quant'].search(company_domain() + [
            ('product_id', 'in', products.ids), ('location_id', 'child_of', location.id)], order='id')
        if quants.try_lock_for_update() != quants:
            raise Conflict('Stock is being updated. Retry.')
        done = set()
        for picking in pickings:
            selected = {k: q for k, q in quantities.items() if rows[k]['moveId'] in picking.move_ids.ids}
            if not selected:
                continue
            wizard = env['stock.return.picking'].create({'picking_id': picking.id})
            for line in wizard.product_return_moves:
                line.quantity = sum(sum(q) for k, q in selected.items() if rows[k]['moveId'] == line.move_id.id)
            action = wizard.action_create_returns()
            returned = env['stock.picking'].browse(action['res_id'])
            if returned.return_id != picking or returned.location_dest_id != location:
                raise UserError('Configure direct native returns to warehouse stock.')
            for move in returned.move_ids:
                matching = {k: q for k, q in selected.items() if rows[k]['moveId'] == move.origin_returned_move_id.id}
                if not matching or move.product_id != move.origin_returned_move_id.product_id:
                    raise UserError('Return move does not match original delivery.')
                move.move_line_ids.unlink()
                for k, q in matching.items():
                    row = rows[k]
                    env['stock.move.line'].create({
                        'move_id': move.id, 'picking_id': returned.id, 'company_id': env.company.id,
                        'product_id': move.product_id.id, 'product_uom_id': move.product_uom.id,
                        'quantity': sum(q), 'lot_id': row['lotId'] or False,
                        'location_id': returned.location_id.id, 'location_dest_id': location.id,
                    })
                    done.add(k)
                if move.product_uom.compare(move.quantity, sum(sum(q) for q in matching.values())) != 0:
                    raise UserError('Return quantities did not reconcile.')
                move.picked = True
            returned.button_validate()
            if returned.state != 'done':
                raise UserError('Native return did not complete.')
            for k, (_, damaged) in selected.items():
                if not damaged:
                    continue
                row = rows[k]
                product = products.browse(row['productId'])
                lot = env['stock.lot'].browse(row['lotId'])
                available = env['stock.quant']._get_available_quantity(product, location, lot_id=lot, strict=True)
                if product.uom_id.compare(available, damaged) < 0:
                    raise UserError('Damaged return pieces are not available to scrap.')
                scrap = env['stock.scrap'].create({
                    'company_id': env.company.id, 'product_id': product.id, 'product_uom_id': product.uom_id.id,
                    'scrap_qty': damaged, 'lot_id': lot.id or False, 'location_id': location.id,
                    'origin': returned.name, 'should_replenish': False,
                })
                scrap.action_validate()
                if scrap.state != 'done' or any(line.lot_id != lot for line in scrap.move_ids.move_line_ids):
                    raise UserError('Damaged return did not reconcile to the delivered lot.')
        if done != set(quantities):
            raise UserError('Return did not cover all selected delivery rows.')
        day = fields.Date.context_today(invoice.with_context(tz='Asia/Colombo'))
        credit = invoice._reverse_moves([{'ref': 'Return of %s: %s' % (invoice.name, reason),
            'date': day, 'invoice_date': day, 'invoice_date_due': day}], cancel=False)
        changes = []
        for line in credit.invoice_line_ids:
            if line.display_type != 'product' or line.product_id.id not in by_product:
                changes.append(Command.delete(line.id))
            else:
                changes.append(Command.update(line.id, {'quantity': by_product[line.product_id.id]}))
        credit.write({'invoice_line_ids': changes})
        credit._sat_set_return_request(key, fingerprint)
        credit.action_post()
        if (credit.state != 'posted' or credit.reversed_entry_id != invoice
                or credit.move_type != 'out_refund'
                or invoice.currency_id.compare_amounts(credit.amount_total + sum(credits.mapped('amount_total')), invoice.amount_total) > 0):
            raise UserError('Native credit exceeds or does not match the original invoice.')
        lines = (invoice.line_ids | credit.line_ids).filtered(
            lambda line: line.account_id.account_type == 'asset_receivable' and not line.reconciled)
        if invoice.amount_residual:
            for account in lines.account_id:
                matching = lines.filtered(lambda line: line.account_id == account)
                if len(matching) > 1:
                    matching.reconcile()
        self._return_rows(order)
        return summary(order)

    @http.route('/sat/api/sales/refund', type='http', auth='user', methods=['POST'])
    def refund(self, payload=None):
        return mutation(self._refund, payload)

    def _refund(self, data, key, fingerprint):
        env = request.env
        if not can_correct(env):
            raise Forbidden('Sales, inventory and accounting manager permissions are required.')
        order = order_for(data.get('orderId'))
        lock(order)
        invoice = invoice_for(order)
        lock(invoice)
        credit = find('account.move', data.get('creditId'), company_domain() + [
            ('reversed_entry_id', '=', invoice.id), ('move_type', '=', 'out_refund'), ('state', '=', 'posted')])
        lock(credit)
        previous = existing(env['account.payment'], key, fingerprint)
        if previous:
            if previous not in (credit.matched_payment_ids | credit._get_reconciled_payments()) or previous.payment_type != 'outbound':
                raise Conflict('Request key already used with different data.')
            return summary(order)
        amount = money(data.get('amount'))
        reference = label(data.get('reference'))
        if data.get('approved') is not True or credit.currency_id.compare_amounts(amount, credit.amount_residual) > 0:
            raise BadRequest('Confirm authorized refund within the remaining credit balance.')
        method = methods('outbound').filtered(lambda m: m.id == positive(data.get('methodId')))
        if len(method) != 1:
            raise BadRequest('Select a configured outbound payment method.')
        balance = credit.amount_residual
        wizard = env['account.payment.register'].with_context(
            active_model='account.move', active_ids=credit.ids).create({
                'journal_id': method.journal_id.id, 'payment_method_line_id': method.id,
                'amount': amount, 'payment_difference_handling': 'open', 'communication': reference,
            })
        if not wizard.can_edit_wizard or method not in wizard.available_payment_method_line_ids:
            raise UserError('Refund requires additional accounting configuration.')
        payments = wizard._create_payments().with_env(env)
        if (len(payments) != 1 or payments.currency_id != credit.currency_id or payments.payment_type != 'outbound'
                or credit.currency_id.compare_amounts(credit.amount_residual, balance - amount) != 0):
            raise UserError('Native refund did not reconcile.')
        payments._sat_set_request(key, fingerprint)
        return summary(order)
