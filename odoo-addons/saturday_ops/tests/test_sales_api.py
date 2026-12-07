import json
from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import uuid4

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestSalesApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        currency = env.ref('base.LKR')
        currency.active = True
        cls.company.currency_id = currency
        cls.warehouse = env['stock.warehouse'].search([
            ('company_id', '=', cls.company.id)], limit=1)
        cls.operator = new_test_user(env, login='sat_sales_operator',
            groups='base.group_user,base.group_partner_manager,stock.group_stock_user,sales_team.group_sale_salesman,account.group_account_invoice',
            company_id=cls.company.id)
        cls.manager = new_test_user(env, login='sat_sales_manager',
            groups='base.group_user,base.group_partner_manager,stock.group_stock_manager,sales_team.group_sale_manager,account.group_account_manager',
            company_id=cls.company.id)
        cls.no_contacts = new_test_user(env, login='sat_sales_no_contacts',
            groups='base.group_user,stock.group_stock_user,sales_team.group_sale_salesman,account.group_account_invoice',
            company_id=cls.company.id)
        cls.no_sales = new_test_user(env, login='sat_sales_denied',
            groups='base.group_user,stock.group_stock_user', company_id=cls.company.id)

        def account(code, kind, reconcile=False):
            return env['account.account'].create({
                'name': 'Synthetic ' + code, 'code': code, 'account_type': kind,
                'reconcile': reconcile, 'company_ids': [Command.set(cls.company.ids)],
            })

        receivable = account('SAT110', 'asset_receivable', True)
        payable = account('SAT210', 'liability_payable', True)
        income = account('SAT400', 'income')
        cash = account('SAT100', 'asset_cash')
        env['ir.default'].set('res.partner', 'property_account_receivable_id', receivable.id,
                              company_id=cls.company.id)
        env['ir.default'].set('res.partner', 'property_account_payable_id', payable.id,
                              company_id=cls.company.id)
        env['account.journal'].create({
            'name': 'Synthetic sales', 'code': 'SATSL', 'type': 'sale',
            'company_id': cls.company.id, 'default_account_id': income.id,
        })
        journal = env['account.journal'].create({
            'name': 'Synthetic cash', 'code': 'SATCS', 'type': 'cash',
            'company_id': cls.company.id, 'default_account_id': cash.id,
        })
        cls.method = journal.inbound_payment_method_line_ids[:1]
        cls.method.payment_account_id = cash
        cls.refund_method = journal.outbound_payment_method_line_ids[:1]
        cls.refund_method.payment_account_id = cash
        # Odoo 19 prefers an active unrestricted pricelist over the config fallback.
        pricelists = env['product.pricelist']
        first = pricelists.search([
            ('company_id', 'in', [False, cls.company.id]),
            ('country_group_ids', '=', False),
        ], order='sequence,id', limit=1)
        pricelist = pricelists.create({
            'name': 'Synthetic LKR', 'currency_id': currency.id, 'company_id': cls.company.id,
            'sequence': first.sequence - 1 if first else 1,
        })
        assert pricelists._get_country_pricelist_multi([])[False] == pricelist
        env['ir.config_parameter'].set_param(
            'res.partner.property_product_pricelist_' + str(cls.company.id), pricelist.id)
        cls.partner = env['res.partner'].create({
            'name': 'Synthetic bill customer', 'company_id': cls.company.id,
            'customer_rank': 1, 'property_account_receivable_id': receivable.id,
            'property_account_payable_id': payable.id, 'property_product_pricelist': pricelist.id,
        })
        cls.products = env['product.product'].create([{
            'name': 'Synthetic paving ' + str(i), 'type': 'consu',
            'is_storable': True, 'sale_ok': True, 'company_id': cls.company.id,
            'invoice_policy': 'order', 'list_price': 100,
            'property_account_income_id': income.id,
            'taxes_id': [Command.clear()],
        } for i in range(2)])
        for product in cls.products:
            env['stock.quant']._update_available_quantity(product, cls.warehouse.lot_stock_id, 10)

    def login(self):
        self.authenticate(self.operator.login, self.operator.login)
        response = self.url_open('/sat/api/sales/options')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()['canCreateCustomer'])
        self.csrf = response.json()['csrf']
        self.scope = response.json()['scope']

    def post(self, action, data):
        return self.url_open('/sat/api/sales/' + action,
            data={'csrf_token': self.csrf, 'payload': json.dumps(dict(data, scope=data.get('scope', self.scope)))})

    def bill_data(self, quantity=10):
        return {'key': str(uuid4()), 'warehouseId': self.warehouse.id,
                'customerId': self.partner.id, 'items': [
                    {'productId': p.id, 'quantity': quantity, 'price': None}
                    for p in self.products]}

    def success(self, action, data):
        result = self.post(action, data)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def stock(self):
        self.env.invalidate_all()
        return [(p.qty_available, p.free_qty) for p in self.products.with_context(
            location=self.warehouse.lot_stock_id.id)]

    def test_bill_retry_reservation_and_cancel(self):
        self.login()
        data = self.bill_data()
        first = self.success('generate', data)
        self.assertEqual(first['total'], 2000)
        self.assertEqual(first['currency'], 'LKR')
        self.assertEqual(first['fulfillment'], 'reserved')
        self.assertEqual(first['paymentState'], 'not_paid')
        self.assertEqual(self.success('generate', data)['id'], first['id'])
        self.assertEqual(self.stock(), [(10, 0), (10, 0)])
        self.assertEqual(self.post('generate', self.bill_data()).status_code, 409)
        changed = dict(data, items=[dict(data['items'][0], quantity=1)])
        self.assertEqual(self.post('generate', changed).status_code, 409)
        cancel = {'key': str(uuid4()), 'orderId': first['id']}
        self.assertEqual(self.success('cancel', cancel)['fulfillment'], 'cancelled')
        self.assertEqual(self.success('cancel', cancel)['fulfillment'], 'cancelled')
        self.assertEqual(self.stock(), [(10, 10), (10, 10)])
        self.env.invalidate_all()
        invoice = self.env['account.move'].browse(first['invoiceId'])
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(len(invoice.reversal_move_ids.filtered(lambda m: m.state == 'posted')), 1)

    def test_partial_payment_retry_and_dispatch(self):
        self.login()
        first = self.success('generate', self.bill_data(2))
        self.assertEqual(first['total'], 400)
        payment = {'key': str(uuid4()), 'orderId': first['id'], 'amount': '150.00',
                   'methodId': self.method.id, 'reference': 'Synthetic receipt'}
        partial = self.success('payment', payment)
        self.assertEqual(partial['outstanding'], 250)
        self.assertEqual(partial['fulfillment'], 'reserved')
        self.assertEqual(self.success('payment', payment)['outstanding'], 250)
        self.assertEqual(self.post('payment', dict(payment, amount='151.00')).status_code, 409)
        excessive = dict(payment, key=str(uuid4()), amount='251')
        self.assertEqual(self.post('payment', excessive).status_code, 400)
        final = self.success('payment', dict(payment, key=str(uuid4()), amount='250'))
        self.assertEqual(final['outstanding'], 0)
        self.assertEqual(final['fulfillment'], 'reserved')
        self.assertEqual(self.stock(), [(10, 8), (10, 8)])
        self.assertEqual(self.post('cancel', {'key': str(uuid4()), 'orderId': first['id']}).status_code, 409)
        dispatch = {'key': str(uuid4()), 'orderId': first['id']}
        self.assertEqual(self.success('dispatch', dispatch)['fulfillment'], 'dispatched')
        self.assertEqual(self.success('dispatch', dispatch)['fulfillment'], 'dispatched')
        self.assertEqual(self.stock(), [(8, 8), (8, 8)])
        self.env.invalidate_all()
        self.assertEqual(self.env['account.payment'].search_count([
            ('sat_sale_key', '=', payment['key'])]), 1)
        reopened = self.url_open('/sat/api/sales/order/' + str(first['id']))
        self.assertEqual(reopened.json()['outstanding'], 0)
        self.assertEqual(reopened.json()['fulfillment'], 'dispatched')

    def test_manager_paid_dispatch_return_credit_and_replay(self):
        self.login()
        first = self.success('generate', self.bill_data(2))
        self.success('payment', {'key': str(uuid4()), 'orderId': first['id'], 'amount': '150',
                                'methodId': self.method.id, 'reference': 'Synthetic partial receipt'})
        self.success('dispatch', {'key': str(uuid4()), 'orderId': first['id']})
        data = {'key': str(uuid4()), 'orderId': first['id'], 'reason': 'Synthetic returned order',
                'goodsReturned': True}
        self.assertEqual(self.post('correct', data).status_code, 403)
        self.authenticate(self.manager.login, self.manager.login)
        options = self.url_open('/sat/api/sales/options').json()
        self.assertTrue(options['canCorrect'])
        self.csrf, self.scope = options['csrf'], options['scope']
        self.assertEqual(self.post('correct', dict(data, goodsReturned=False)).status_code, 400)
        corrected = self.success('correct', data)
        self.assertEqual(corrected['fulfillment'], 'returned')
        self.assertEqual(corrected['outstanding'], 0)
        self.assertEqual(corrected['creditOutstanding'], 150)
        self.assertEqual(self.stock(), [(10, 10), (10, 10)])
        self.assertEqual(self.success('correct', data)['creditNote'], corrected['creditNote'])
        self.assertEqual(self.post('correct', dict(data, reason='Different')).status_code, 409)
        self.assertEqual(self.post('correct', dict(data, key=str(uuid4()))).status_code, 409)
        self.env.invalidate_all()
        order = self.env['sale.order'].browse(first['id'])
        invoice = self.env['account.move'].browse(first['invoiceId'])
        self.assertEqual(invoice.reversal_move_ids, order.sat_credit_note_id)
        self.assertEqual(order.sat_credit_note_id.state, 'posted')
        self.assertEqual(len(order.picking_ids.filtered(lambda p: p.return_id)), 1)
        self.assertEqual(len(invoice._get_reconciled_payments()), 1)

    def test_partial_damaged_return_and_refund(self):
        self.login()
        first = self.success('generate', self.bill_data(3))
        self.success('payment', {'key': str(uuid4()), 'orderId': first['id'], 'amount': '600',
                                 'methodId': self.method.id, 'reference': 'Synthetic paid bill'})
        self.success('dispatch', {'key': str(uuid4()), 'orderId': first['id']})
        path = '/sat/api/sales/returns/' + str(first['id'])
        self.assertEqual(self.url_open(path).status_code, 403)
        self.authenticate(self.manager.login, self.manager.login)
        options = self.url_open('/sat/api/sales/options').json()
        self.csrf, self.scope = options['csrf'], options['scope']
        rows = self.url_open(path).json()['rows']
        row = next(r for r in rows if r['productId'] == self.products[0].id)
        data = {'key': str(uuid4()), 'orderId': first['id'], 'reason': 'Synthetic partial return',
                'approveCredit': True, 'items': [{'rowKey': row['key'], 'good': 1, 'damaged': 1}]}
        bad = dict(data, items=[{'rowKey': row['key'], 'good': 3, 'damaged': 1}])
        self.assertEqual(self.post('return', bad).status_code, 400)
        self.assertEqual(self.stock(), [(7, 7), (7, 7)])
        result = self.success('return', data)
        self.assertEqual(result['fulfillment'], 'partially returned')
        self.assertEqual(result['credits'][0]['total'], 200)
        self.assertEqual(result['credits'][0]['outstanding'], 200)
        self.assertEqual(self.stock(), [(8, 8), (7, 7)])
        self.assertEqual(self.success('return', data)['credits'], result['credits'])
        self.assertEqual(self.post('return', dict(data, reason='Changed')).status_code, 409)
        remaining = next(r for r in self.url_open(path).json()['rows'] if r['key'] == row['key'])
        self.assertEqual(remaining['remaining'], 1)
        credit = result['credits'][0]
        refund = {'key': str(uuid4()), 'orderId': first['id'], 'creditId': credit['id'],
                  'amount': '80', 'methodId': self.refund_method.id, 'reference': 'Synthetic refund', 'approved': True}
        self.assertEqual(self.post('refund', dict(refund, amount='201')).status_code, 400)
        result = self.success('refund', refund)
        self.assertEqual(result['credits'][0]['outstanding'], 120)
        self.assertEqual(self.success('refund', refund)['credits'][0]['outstanding'], 120)
        self.assertEqual(self.post('refund', dict(refund, amount='81')).status_code, 409)
        final = dict(refund, key=str(uuid4()), amount='120', reference='Synthetic final refund')
        self.assertEqual(self.success('refund', final)['credits'][0]['outstanding'], 0)
        last = dict(data, key=str(uuid4()), items=[{'rowKey': remaining['key'], 'good': 1, 'damaged': 0}])
        self.assertEqual(len(self.success('return', last)['credits']), 2)
        self.assertEqual(self.stock(), [(9, 9), (7, 7)])
        payments = self.url_open('/sat/api/sales/payments/' + str(first['id'])).json()['rows']
        self.assertEqual(len(payments), 3)
        self.assertEqual(sum(p['amount'] for p in payments if p['direction'] == 'outbound'), 200)
        self.env.invalidate_all()
        self.assertEqual(self.env['account.move'].search_count([('sat_return_key', '=', data['key'])]), 1)
        self.assertEqual(self.env['account.payment'].search_count([('sat_sale_key', '=', refund['key'])]), 1)

    def test_daily_sales_and_payment_history(self):
        self.login()
        first = self.success('generate', self.bill_data(2))
        today = datetime.now(ZoneInfo('Asia/Colombo')).date().isoformat()
        history = self.url_open('/sat/api/sales/history?day=' + today)
        self.assertEqual(history.status_code, 200)
        self.assertIn(first['id'], [row['id'] for row in history.json()['rows']])
        self.assertEqual(self.url_open('/sat/api/sales/history?day=invalid').status_code, 400)
        self.assertEqual(self.url_open('/sat/api/sales/history?day=2000-01-01').json()['rows'], [])
        url = '/sat/api/sales/payments/' + str(first['id'])
        self.assertEqual(self.url_open(url).json()['rows'], [])
        payment = {'key': str(uuid4()), 'orderId': first['id'], 'amount': '150.00',
                   'methodId': self.method.id, 'reference': 'Synthetic history receipt'}
        self.success('payment', payment)
        self.success('payment', payment)
        rows = self.url_open(url).json()['rows']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['amount'], 150)
        self.assertEqual(rows[0]['reference'], payment['reference'])
        self.assertEqual(rows[0]['currency'], 'LKR')
        self.assertTrue(rows[0]['reconciled'])
        self.assertEqual(self.url_open(url + '?page=2').json()['rows'], [])
        self.authenticate(self.no_sales.login, self.no_sales.login)
        self.assertEqual(self.url_open(url).status_code, 403)
        self.assertEqual(self.url_open('/sat/api/sales/history?day=' + today).status_code, 403)

    def test_rollback_and_authorization(self):
        self.login()
        invalid = self.bill_data(11)
        invalid.update(customerId=None, customerName='Synthetic rollback customer')
        self.assertEqual(self.post('generate', invalid).status_code, 409)
        self.env.invalidate_all()
        self.assertFalse(self.env['res.partner'].search([('name', '=', invalid['customerName'])]))
        self.assertFalse(self.env['sale.order'].search([('sat_sale_key', '=', invalid['key'])]))
        self.assertEqual(self.stock(), [(10, 10), (10, 10)])
        price = self.bill_data(1)
        price['items'][0]['price'] = '0.01'
        self.assertEqual(self.post('generate', price).status_code, 403)
        invalid_qty = self.bill_data(0)
        self.assertEqual(self.post('generate', invalid_qty).status_code, 400)
        self.assertEqual(self.stock(), [(10, 10), (10, 10)])
        self.authenticate(self.no_contacts.login, self.no_contacts.login)
        options = self.url_open('/sat/api/sales/options').json()
        self.assertFalse(options['canCreateCustomer'])
        self.csrf = options['csrf']
        self.scope = options['scope']
        self.assertEqual(self.post('generate', invalid).status_code, 403)
        self.authenticate(self.no_sales.login, self.no_sales.login)
        self.assertEqual(self.url_open('/sat/api/sales/options').status_code, 403)
        self.assertEqual(self.url_open('/sat/api/sales/history').status_code, 403)

    def test_create_customer_and_reopen_history(self):
        self.login()
        data = self.bill_data(1)
        data.update(customerId=None, customerName='Synthetic new customer')
        bill = self.success('generate', data)
        self.assertEqual(bill['customer'], data['customerName'])
        self.assertEqual(self.success('generate', data)['id'], bill['id'])
        self.env.invalidate_all()
        self.assertEqual(self.env['res.partner'].search_count([
            ('name', '=', data['customerName'])]), 1)
        history = self.url_open('/sat/api/sales/history')
        self.assertEqual(history.status_code, 200, history.text)
        self.assertIn(bill['id'], [row['id'] for row in history.json()['rows']])
        # Missing CSRF must be rejected before any new native order is created.
        data['key'] = str(uuid4())
        rejected = self.url_open('/sat/api/sales/generate', data={'payload': json.dumps(data)})
        self.assertIn(rejected.status_code, (400, 403))
        self.env.invalidate_all()
        self.assertFalse(self.env['sale.order'].search([('sat_sale_key', '=', data['key'])]))

    def test_lost_response_reauthentication_and_scope(self):
        self.login()
        data = self.bill_data(1)
        first_scope = self.scope
        # Ignore the committed response, then start a fresh authenticated session.
        self.assertEqual(self.post('generate', data).status_code, 200)
        self.login()
        self.assertEqual(self.scope, first_scope)
        bill = self.success('generate', data)
        self.assertEqual(bill['requestKey'], data['key'])
        self.assertEqual(bill['scope'], first_scope)
        self.assertEqual(bill['outcome'], 'committed')
        self.env.invalidate_all()
        self.assertEqual(self.env['sale.order'].search_count([('sat_sale_key', '=', data['key'])]), 1)
        self.assertEqual(self.stock(), [(10, 9), (10, 9)])
        payment = {'key': str(uuid4()), 'orderId': bill['id'], 'amount': '50',
                   'methodId': self.method.id}
        self.assertEqual(self.post('payment', payment).status_code, 200)
        self.login()
        self.assertEqual(self.success('payment', payment)['outstanding'], 150)
        self.env.invalidate_all()
        self.assertEqual(self.env['account.payment'].search_count([('sat_sale_key', '=', payment['key'])]), 1)
        self.authenticate(self.no_contacts.login, self.no_contacts.login)
        options = self.url_open('/sat/api/sales/options').json()
        self.assertNotEqual(options['scope'], first_scope)
        self.csrf = options['csrf']
        self.scope = options['scope']
        self.assertEqual(self.post('generate', dict(data, scope=first_scope)).status_code, 403)
        self.assertEqual(self.post('payment', dict(payment, scope=first_scope)).status_code, 403)
        self.assertEqual(self.stock(), [(10, 9), (10, 9)])

    def test_native_orm_request_metadata_protection(self):
        self.login()
        data = self.bill_data(1)
        bill = self.success('generate', data)
        payment = {'key': str(uuid4()), 'orderId': bill['id'], 'amount': '50',
                   'methodId': self.method.id}
        self.success('payment', payment)
        self.env.invalidate_all()
        order = self.env['sale.order'].browse(bill['id']).with_user(self.operator)
        receipt = self.env['account.payment'].search([
            ('sat_sale_key', '=', payment['key'])]).with_user(self.operator)
        for record in (order, receipt):
            record.check_access('write')
            record.browse().check_access('create')
            for field in ('sat_sale_key', 'sat_sale_hash'):
                for value in (False, 'forged'):
                    with self.assertRaises(AccessError), self.env.cr.savepoint():
                        record.write({field: value})
                    with self.assertRaises(AccessError), self.env.cr.savepoint():
                        record.create({field: value})
                    with self.assertRaises(AccessError), self.env.cr.savepoint():
                        record.with_context(**{'default_' + field: value}).create({})
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                record.unlink()
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                record.write({'company_id': False})
        self.assertEqual(order.sat_sale_key, data['key'])
        self.assertEqual(receipt.sat_sale_key, payment['key'])
        self.assertEqual(self.success('generate', data)['id'], bill['id'])
        self.assertEqual(self.success('payment', payment)['outstanding'], 150)

    def test_lot_reservation_dispatch_and_held_stock(self):
        env = self.env
        product = env['product.product'].create({
            'name': 'Synthetic tracked paving', 'type': 'consu', 'is_storable': True,
            'tracking': 'lot', 'sale_ok': True, 'company_id': self.company.id,
            'invoice_policy': 'order', 'list_price': 100,
            'property_account_income_id': self.products[0].property_account_income_id.id,
            'taxes_id': [Command.clear()],
        })
        stock = self.warehouse.lot_stock_id
        holding = env['stock.location'].create({
            'name': 'Synthetic curing area', 'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id, 'company_id': self.company.id,
        })
        lots = env['stock.lot'].create([
            {'name': 'Synthetic lot ' + str(i), 'product_id': product.id, 'company_id': self.company.id}
            for i in range(3)
        ])
        quant = env['stock.quant']
        for lot, location, quantity in [(lots[0], stock, 4), (lots[1], stock, 6), (lots[2], holding, 20)]:
            quant._update_available_quantity(product, location, quantity, lot_id=lot)
        self.login()
        options = self.url_open('/sat/api/sales/products?warehouse_id=%s&template_id=%s' %
                                (self.warehouse.id, product.product_tmpl_id.id))
        self.assertEqual(options.status_code, 200, options.text)
        self.assertEqual(options.json()['rows'][0]['available'], 10)
        data = self.bill_data()
        data['items'] = [{'productId': product.id, 'quantity': 11, 'price': None}]
        self.assertEqual(self.post('generate', data).status_code, 409)
        data['items'][0]['quantity'] = 10
        data['key'] = str(uuid4())
        bill = self.success('generate', data)
        self.env.invalidate_all()
        order = env['sale.order'].browse(bill['id'])
        self.assertEqual(set(order.picking_ids.move_line_ids.lot_id.ids), set(lots[:2].ids))
        self.assertEqual(self.success('cancel', {'key': str(uuid4()), 'orderId': bill['id']})['fulfillment'], 'cancelled')
        self.env.invalidate_all()
        self.assertEqual(product.with_context(location=stock.id).free_qty, 10)
        data['key'] = str(uuid4())
        bill = self.success('generate', data)
        self.assertEqual(self.success('dispatch', {'key': str(uuid4()), 'orderId': bill['id']})['fulfillment'], 'dispatched')
        self.env.invalidate_all()
        self.assertEqual(product.with_context(location=stock.id).qty_available, 0)
        self.assertEqual(product.with_context(location=holding.id).qty_available, 20)
