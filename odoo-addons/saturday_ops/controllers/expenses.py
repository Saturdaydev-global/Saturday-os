import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from odoo import Command, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from psycopg2.errors import UniqueViolation
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from .operations import json_response, parse_positive
from .sales import company_domain, label, money, positive, request_scope


def require_invoicing(manager=False):
    env = request.env
    if not env.user.has_group('account.group_account_invoice') or (
            manager and not env.user.has_group('account.group_account_manager')):
        raise Forbidden('Invoicing or accounting manager permission is required.')
    return env


def scoped_record(model, record_id, extra=None, shared=False):
    env = request.env
    domain = [('company_id', 'in', [False, env.company.id])] if shared else company_domain()
    record = env[model].search(domain + [('id', '=', positive(record_id))] + (extra or []), limit=1)
    if not record:
        raise NotFound('Record not found.')
    return record


def bill_for(record_id):
    return scoped_record('account.move', record_id, [('move_type', '=', 'in_invoice')])


def bill_row(bill):
    utility = bill.sat_utility_account_id
    return {'id': bill.id, 'name': bill.name or 'Draft', 'supplier': bill.partner_id.display_name,
            'reference': bill.ref or '', 'date': str(bill.invoice_date or ''),
            'due': str(bill.invoice_date_due or ''), 'state': bill.state,
            'paymentState': bill.payment_state, 'total': bill.amount_total,
            'outstanding': bill.amount_residual, 'currency': bill.currency_id.name,
            'utility': utility.name or '', 'month': str(bill.sat_billing_month or '')}


def payment_rows(bill):
    reconciled = bill._get_reconciled_payments()
    linked = bill.matched_payment_ids | reconciled
    return [{'id': p.id, 'name': p.name or '', 'reference': p.sat_vendor_intent_ref or p.memo or '',
             'amount': p.amount, 'currency': p.currency_id.name, 'date': str(p.date),
             'method': p.payment_method_line_id.name, 'state': p.state,
             'reconciled': p in reconciled}
            for p in bill.env['account.payment'].search(company_domain() + [('id', 'in', linked.ids)], order='date desc,id desc')]


def methods():
    env = request.env
    return env['account.payment.method.line'].search([
        ('journal_id.company_id', '=', env.company.id), ('journal_id.type', 'in', ['bank', 'cash']),
        ('payment_type', '=', 'outbound'), ('payment_account_id', '!=', False),
        ('journal_id.currency_id', 'in', [False, env.ref('base.LKR').id]),
    ], order='id')


def parse_day(value):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError()
        return parsed
    except (TypeError, ValueError):
        raise BadRequest('Enter a valid date.')


def locked(record):
    record.check_access('write')
    if record.try_lock_for_update() != record:
        raise Conflict('Record is being updated. Retry.')
    record.invalidate_recordset()


class SaturdayExpenses(http.Controller):
    @http.route('/sat/api/expenses/options', type='http', auth='user', methods=['GET'])
    def options(self, supplier='', product=''):
        env = require_invoicing()
        accounts = env['saturday.utility.account'].search(company_domain(), order='kind,name,id', limit=501)
        if len(accounts) > 500:
            raise BadRequest('Utility account list exceeds 500.')
        suppliers = env['res.partner'].search([
            ('company_id', 'in', [False, env.company.id]), ('type', '=', 'contact'),
            ('name', 'ilike', label(supplier, required=False)),
        ], order='name,id', limit=51)
        products = env['product.product'].search([
            ('company_id', 'in', [False, env.company.id]), ('purchase_ok', '=', True),
            ('type', '=', 'service'), ('name', 'ilike', label(product, required=False)),
        ], order='name,id', limit=51)
        journals = env['account.journal'].search(company_domain() + [
            ('type', '=', 'purchase'), ('currency_id', 'in', [False, env.ref('base.LKR').id])], order='id')
        return json_response({
            'scope': request_scope(), 'csrf': request.csrf_token(),
            'canConfigure': env.user.has_group('account.group_account_manager'),
            'accounts': [{'id': a.id, 'name': a.name, 'kind': a.kind,
                          'reference': a.account_reference, 'supplier': a.partner_id.display_name}
                         for a in accounts],
            'suppliers': [{'id': p.id, 'name': p.display_name} for p in suppliers[:50]],
            'moreSuppliers': len(suppliers) > 50,
            'products': [{'id': p.id, 'name': p.display_name} for p in products[:50]],
            'moreProducts': len(products) > 50,
            'journals': [{'id': j.id, 'name': j.name} for j in journals],
            'methods': [{'id': m.id, 'name': m.display_name} for m in methods()],
        })

    @http.route('/sat/api/expenses/history', type='http', auth='user', methods=['GET'])
    def history(self, page='1', day='', supplier_id=None, utility_id=None):
        env = require_invoicing()
        domain = company_domain() + [('move_type', '=', 'in_invoice')]
        if day:
            # Daily invoice report is a sensitive financial report. Operators retain bill lookup.
            require_invoicing(manager=True)
            domain += [('invoice_date', '=', parse_day(day)), ('state', '=', 'posted')]
        if supplier_id:
            supplier = scoped_record('res.partner', parse_positive(supplier_id, 'supplier'), shared=True)
            domain.append(('partner_id', '=', supplier.id))
        if utility_id:
            utility = scoped_record('saturday.utility.account', parse_positive(utility_id, 'utility'))
            domain.append(('sat_utility_account_id', '=', utility.id))
        offset = (parse_positive(page, 'page', maximum=10000) - 1) * 25
        bills = env['account.move'].search(domain, order='invoice_date desc,id desc', offset=offset, limit=26)
        return json_response({'rows': [bill_row(b) for b in bills[:25]], 'more': len(bills) > 25})

    @http.route('/sat/api/expenses/payment-report', type='http', auth='user', methods=['GET'])
    def payment_report(self, day=None, page='1'):
        env = require_invoicing(manager=True)
        day = parse_day(day) if day else datetime.now(ZoneInfo('Asia/Colombo')).date()
        offset = (parse_positive(page, 'page', maximum=10000) - 1) * 25
        payments = env['account.payment'].search(company_domain() + [
            ('partner_type', '=', 'supplier'), ('payment_type', '=', 'outbound'),
            ('state', 'in', ['paid', 'in_process']), ('date', '=', day),
        ], order='id desc', offset=offset, limit=26)
        return json_response({'rows': [
            {'id': p.id, 'name': p.name or '', 'supplier': p.partner_id.display_name,
             'reference': p.sat_vendor_intent_ref or p.memo or '', 'amount': p.amount,
             'currency': p.currency_id.name, 'date': str(p.date),
             'method': p.payment_method_line_id.name, 'journal': p.journal_id.name,
             'state': p.state} for p in payments[:25]], 'more': len(payments) > 25})

    @http.route('/sat/api/expenses/bill/<int:bill_id>', type='http', auth='user', methods=['GET'])
    def bill(self, bill_id):
        require_invoicing()
        bill = bill_for(bill_id)
        return json_response(dict(bill_row(bill), payments=payment_rows(bill)))

    @http.route('/sat/api/expenses/write/<string:action>', type='http', auth='user', methods=['POST'], csrf=True)
    def write(self, action, payload=None, scope=None):
        env = require_invoicing()
        if scope != request_scope():
            raise Forbidden('Sign in to the original account and company.')
        handlers = {'utility': self._utility, 'bill': self._utility_bill,
                    'post': self._post_bill, 'payment': self._pay, 'purchase-bill': self._purchase_bill}
        if action not in handlers:
            raise NotFound()
        try:
            if not isinstance(payload, str) or len(payload) > 40000:
                raise BadRequest('Invalid request.')
            data = json.loads(payload)
            if not isinstance(data, dict):
                raise BadRequest('Invalid request.')
            with env.cr.savepoint():
                result = handlers[action](data)
            return json_response({'action': action, 'scope': scope, 'recorded': True, 'result': result})
        except AccessError:
            raise Forbidden('Permission is required.')
        except UniqueViolation:
            return request.make_json_response({'error': 'Another request recorded this reference. Retry the same entry.'}, status=409)
        except (ValueError, TypeError):
            return request.make_json_response({'error': 'Invalid request.', 'recorded': False, 'scope': scope, 'action': action}, status=400)
        except UserError as exc:
            return request.make_json_response({'error': str(exc), 'recorded': False, 'scope': scope, 'action': action}, status=400)
        except (BadRequest, Conflict, NotFound) as exc:
            return request.make_json_response({'error': exc.description, 'recorded': False if exc.code == 400 else None,
                                               'scope': scope, 'action': action}, status=exc.code)

    def _utility(self, data):
        env = require_invoicing(manager=True)
        kind = data.get('kind')
        if kind not in ('water', 'electricity'):
            raise BadRequest('Select a utility type.')
        name, reference = label(data.get('name')), label(data.get('reference'))
        supplier = scoped_record('res.partner', data.get('supplierId'), shared=True)
        model = env['saturday.utility.account'].with_context(active_test=False)
        existing = model.search(company_domain() + [('kind', '=', kind), ('account_reference', '=', reference)], limit=1)
        if existing:
            if existing.name != name or existing.partner_id != supplier or not existing.active:
                raise Conflict('This account number is already configured with different details.')
            return {'id': existing.id}
        account = model.create({'company_id': env.company.id, 'name': name, 'kind': kind,
                                'partner_id': supplier.id, 'account_reference': reference})
        return {'id': account.id}

    def _utility_bill(self, data):
        env = require_invoicing()
        account = scoped_record('saturday.utility.account', data.get('accountId'))
        product = scoped_record('product.product', data.get('productId'), [
            ('type', '=', 'service'), ('purchase_ok', '=', True)], shared=True)
        journal = scoped_record('account.journal', data.get('journalId'), [('type', '=', 'purchase')])
        lkr = env.ref('base.LKR')
        if not lkr.active or (journal.currency_id and journal.currency_id != lkr):
            raise BadRequest('Configure an LKR purchase journal.')
        month, issued, due = (parse_day(data.get(key)) for key in ('month', 'date', 'due'))
        if month.day != 1 or due < issued:
            raise BadRequest('Use the first day of the billing month and a valid due date.')
        reference, net = label(data.get('reference')), money(data.get('net'))
        model = env['account.move']
        existing = model.search(company_domain() + [('sat_utility_account_id', '=', account.id),
                                                     ('sat_billing_month', '=', month)], limit=1)
        if existing:
            lines = existing.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
            if (existing.ref != reference or existing.invoice_date != issued or existing.invoice_date_due != due
                    or existing.journal_id != journal or len(lines) != 1 or lines.product_id != product
                    or lines.quantity != 1 or lkr.compare_amounts(lines.price_unit, net) != 0
                    or existing.state == 'cancel'):
                raise Conflict('A different bill already exists for this utility account and month.')
            return bill_row(existing)
        bill = model.create({
            'company_id': env.company.id, 'move_type': 'in_invoice', 'partner_id': account.partner_id.id,
            'currency_id': lkr.id, 'journal_id': journal.id, 'invoice_date': issued,
            'invoice_payment_term_id': False, 'invoice_date_due': due, 'ref': reference,
            'sat_utility_account_id': account.id, 'sat_billing_month': month,
            'invoice_line_ids': [Command.create({'product_id': product.id, 'quantity': 1, 'price_unit': net})],
        })
        if bill.invoice_date_due != due or not bill.invoice_line_ids.account_id:
            raise UserError('Configure the expense product and payable account before creating bills.')
        return bill_row(bill)

    def _purchase_bill(self, data):
        env = require_invoicing()
        if not env.user.has_group('purchase.group_purchase_user'):
            raise Forbidden('Purchasing access is required.')
        order = scoped_record('purchase.order', data.get('orderId'))
        locked(order)
        if order.state != 'purchase' or not order.order_line or not all(
                line.product_id.sat_raw_material and line.product_id.purchase_method == 'receive'
                for line in order.order_line.filtered(lambda line: not line.display_type)):
            raise BadRequest('Select a confirmed raw material purchase billed on receipt.')
        # A native existing draft is reopened rather than creating a duplicate.
        # The explicit one-bill-per-receipt-snapshot rule prevents an uncertain retry
        # from invoicing newly received quantities.
        snapshot = data.get('snapshot')
        actual = {str(line.id): line.qty_received for line in order.order_line if not line.display_type}
        if snapshot != actual:
            raise Conflict('Received quantities changed. Reload the purchase before billing.')
        drafts = order.invoice_ids.filtered(lambda bill: bill.state == 'draft' and bill.move_type == 'in_invoice')
        if len(drafts) > 1:
            raise Conflict('Review multiple existing draft bills in Management.')
        if drafts:
            return bill_row(drafts)
        if order.invoice_status != 'to invoice':
            existing = order.invoice_ids.filtered(lambda bill: bill.state == 'posted' and bill.move_type == 'in_invoice')
            if len(existing) == 1:
                return bill_row(existing)
            raise Conflict('No unbilled receipt quantities. Review supplier bill history.')
        before = order.invoice_ids
        order.action_create_invoice()
        created = order.invoice_ids - before
        if len(created) != 1:
            raise UserError('Native purchase did not create exactly one bill.')
        return bill_row(created)

    @http.route('/sat/api/expenses/purchases', type='http', auth='user', methods=['GET'])
    def purchases(self, page='1'):
        env = require_invoicing()
        if not env.user.has_group('purchase.group_purchase_user'):
            raise Forbidden('Purchasing access is required.')
        domain = company_domain() + [('state', '=', 'purchase'),
                                    ('order_line.product_id.sat_raw_material', '=', True)]
        offset = (parse_positive(page, 'page', maximum=10000) - 1) * 25
        orders = env['purchase.order'].search(domain, order='id desc', offset=offset, limit=26)
        return json_response({'rows': [
            {'id': o.id, 'name': o.name + ' · ' + o.partner_id.display_name,
             'status': o.invoice_status, 'snapshot': {str(l.id): l.qty_received for l in o.order_line if not l.display_type}}
            for o in orders[:25]], 'more': len(orders) > 25})

    def _post_bill(self, data):
        bill = bill_for(data.get('billId'))
        locked(bill)
        reference = label(data.get('reference'))
        issued = parse_day(data.get('date'))
        due = parse_day(data.get('due'))
        expected = money(data.get('total'), allow_zero=True)
        if due < issued or bill.currency_id.compare_amounts(bill.amount_total, expected) != 0:
            raise BadRequest('Review the native bill total and dates before posting.')
        if bill.state == 'posted':
            if (bill.ref, bill.invoice_date, bill.invoice_date_due) != (reference, issued, due):
                raise Conflict('This posted bill has different details.')
            return bill_row(bill)
        if bill.state != 'draft':
            raise BadRequest('Select a draft bill.')
        bill.write({'ref': reference, 'invoice_date': issued, 'invoice_payment_term_id': False, 'invoice_date_due': due})
        if bill.currency_id.compare_amounts(bill.amount_total, expected) != 0 or bill.invoice_date_due != due:
            raise UserError('Bill total or due date changed. Review before posting.')
        bill.action_post()
        if bill.state != 'posted':
            raise UserError('Native bill did not post.')
        return bill_row(bill)

    def _pay(self, data):
        env = require_invoicing()
        bill = bill_for(data.get('billId'))
        locked(bill)
        amount = money(data.get('amount'))
        reference = label(data.get('reference'), maximum=80).upper()
        day = parse_day(data.get('date'))
        method = methods().filtered(lambda m: m.id == positive(data.get('methodId')))
        if not method or bill.state != 'posted' or bill.currency_id != env.ref('base.LKR'):
            raise BadRequest('Select a posted LKR bill and configured payment method.')
        existing = env['account.payment'].search(company_domain() + [
            ('sat_vendor_request_key', '=', f'v2:{env.company.id}:{reference}')], limit=1)
        if existing:
            linked = bill.matched_payment_ids | bill._get_reconciled_payments()
            if (existing not in linked or existing.state not in ('paid', 'in_process')
                    or existing.date != day or existing.payment_method_line_id != method
                    or existing.currency_id != bill.currency_id or existing.memo != reference
                    or bill.currency_id.compare_amounts(existing.amount, amount) != 0):
                raise Conflict('This voucher reference belongs to different payment details.')
            return bill_row(bill)
        if bill.currency_id.compare_amounts(amount, bill.amount_residual) > 0:
            raise BadRequest('Payment exceeds the outstanding balance.')
        wizard = env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create({
            'journal_id': method.journal_id.id, 'payment_method_line_id': method.id,
            'amount': amount, 'payment_date': day, 'communication': reference,
            'payment_difference_handling': 'open', 'sat_vendor_intent_ref': reference,
        })
        payment = wizard._create_payments()
        if len(payment) != 1 or payment.state not in ('paid', 'in_process'):
            raise UserError('Native vendor payment did not complete.')
        return bill_row(bill)
