import json
from uuid import uuid4
from datetime import datetime
from zoneinfo import ZoneInfo

from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestPurchasing(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.lkr = cls.env.ref('base.LKR')
        cls.lkr.active = True
        cls.warehouse = cls.env['stock.warehouse'].search([
            ('company_id', '=', cls.company.id)], limit=1)
        cls.supplier = cls.env['res.partner'].create({'name': 'Synthetic supplier'})
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Synthetic receiver', 'company_id': cls.company.id})
        cls.material = cls.env['product.product'].create({
            'name': 'Synthetic cement', 'type': 'consu', 'is_storable': True,
            'purchase_ok': True, 'sale_ok': False, 'sat_raw_material': True,
            'purchase_method': 'receive', 'company_id': cls.company.id,
        })

    def test_native_purchase_receipt_and_retry(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.supplier.id, 'currency_id': self.lkr.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': self.material.id, 'product_qty': 100,
                'product_uom_id': self.material.uom_id.id, 'price_unit': 200,
                'date_planned': fields.Datetime.now(),
            })],
        })
        order.button_confirm()
        picking = order.picking_ids
        self.assertEqual(len(picking), 1)
        picking.move_ids.quantity = 100
        picking.move_ids.picked = True
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.button_validate()
        picking.write({
            'sat_delivery_note': 'SYNTH-DELIVERY-1',
            'sat_supplier_representative': 'Synthetic representative',
            'sat_receiving_employee_id': self.employee.id,
        })
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(order.order_line.qty_received, 100)
        material = self.material.with_context(location=self.warehouse.lot_stock_id.id)
        self.assertEqual(material.qty_available, 100)
        picking.button_validate()
        material.invalidate_recordset()
        self.assertEqual(material.qty_available, 100)
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            picking.copy({'sat_delivery_note': 'SYNTH-DELIVERY-1'})
            self.env.flush_all()

    def test_partial_receipt_backorder_and_evidence(self):
        self.warehouse.in_type_id.create_backorder = 'always'
        order = self.env['purchase.order'].create({
            'partner_id': self.supplier.id, 'currency_id': self.lkr.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': self.material.id, 'product_qty': 100,
                'product_uom_id': self.material.uom_id.id, 'price_unit': 200,
                'date_planned': fields.Datetime.now(),
            })],
        })
        order.button_confirm()
        first = order.picking_ids
        first.move_ids.quantity = 60
        first.move_ids.picked = True
        evidence = {
            'sat_supplier_representative': 'Synthetic representative',
            'sat_receiving_employee_id': self.employee.id,
        }
        first.write(dict(evidence, sat_delivery_note='SYNTH-PARTIAL-1'))
        first.button_validate()
        self.assertEqual(first.state, 'done')
        self.assertEqual(order.order_line.qty_received, 60)
        backorder = order.picking_ids - first
        self.assertEqual(len(backorder), 1)
        self.assertEqual(backorder.backorder_id, first)
        self.assertEqual(backorder.move_ids.product_uom_qty, 40)
        self.assertFalse(backorder.sat_delivery_note)
        self.assertFalse(backorder.sat_receiving_employee_id)
        first.button_validate()
        self.assertEqual(order.order_line.qty_received, 60)
        backorder.move_ids.quantity = 40
        backorder.move_ids.picked = True
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            backorder.button_validate()
        backorder.write(dict(evidence, sat_delivery_note='SYNTH-PARTIAL-2'))
        backorder.button_validate()
        self.assertEqual(backorder.state, 'done')
        self.assertEqual(order.order_line.qty_received, 100)
        material = self.material.with_context(location=self.warehouse.lot_stock_id.id)
        self.assertEqual(material.qty_available, 100)
        self.assertEqual(len(order.picking_ids), 2)

    def test_utility_configuration_permissions(self):
        accounts = self.env['saturday.utility.account'].create([
            {'name': f'Synthetic {kind} {number}', 'kind': kind,
             'partner_id': self.supplier.id, 'account_reference': f'TEST-{kind}-{number}'}
            for kind, count in [('water', 4), ('electricity', 5)]
            for number in range(1, count + 1)
        ])
        self.assertEqual(len(accounts.filtered(lambda a: a.kind == 'water')), 4)
        self.assertEqual(len(accounts.filtered(lambda a: a.kind == 'electricity')), 5)
        worker = new_test_user(self.env, login='sat_purchase_worker_test',
                               groups='base.group_user,stock.group_stock_user')
        with self.assertRaises(AccessError):
            accounts.with_user(worker).read(['account_reference'])
        with self.assertRaises(AccessError):
            accounts.with_user(worker).write({'name': 'Unauthorized'})
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            accounts[0].copy()
            self.env.flush_all()


@tagged('-at_install', 'post_install')
class TestUtilityPayments(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lkr = cls.env.ref('base.LKR')
        cls.lkr.active = True
        cls.company = cls.env['res.company'].create({
            'name': 'Synthetic LKR accounting', 'currency_id': cls.lkr.id})
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        def account(code, kind, reconcile=False):
            return cls.env['account.account'].create({
                'name': code, 'code': code, 'account_type': kind,
                'company_ids': [Command.set(cls.company.ids)], 'reconcile': reconcile,
            })
        cls.payable = account('200000', 'liability_payable', True)
        cls.expense = account('600000', 'expense')
        cls.cash_account = account('100000', 'asset_cash')
        cls.purchase_journal = cls.env['account.journal'].create({
            'name': 'Synthetic purchases', 'code': 'SPUR', 'type': 'purchase',
            'company_id': cls.company.id,
        })
        cls.cash = cls.env['account.journal'].create({
            'name': 'Synthetic cash', 'code': 'SCAS', 'type': 'cash',
            'company_id': cls.company.id, 'default_account_id': cls.cash_account.id,
        })
        cls.cash.outbound_payment_method_line_ids.payment_account_id = cls.cash_account
        cls.supplier = cls.env['res.partner'].create({
            'name': 'Synthetic utility supplier', 'company_id': cls.company.id,
            'property_account_payable_id': cls.payable.id,
        })
        cls.utility = cls.env['saturday.utility.account'].create({
            'name': 'Synthetic water', 'kind': 'water', 'company_id': cls.company.id,
            'partner_id': cls.supplier.id, 'account_reference': 'TEST-UTILITY',
        })

    def bill_values(self):
        return {
            'move_type': 'in_invoice', 'partner_id': self.supplier.id,
            'journal_id': self.purchase_journal.id, 'company_id': self.company.id,
            'currency_id': self.lkr.id, 'invoice_date': '2026-12-01',
            'invoice_date_due': '2026-12-20', 'sat_utility_account_id': self.utility.id,
            'sat_billing_month': '2026-12-01', 'ref': 'TEST-BILL',
            'invoice_line_ids': [Command.create({
                'name': 'Water', 'quantity': 1, 'price_unit': 1000,
                'account_id': self.expense.id, 'tax_ids': [Command.clear()],
            })],
        }

    def test_native_partial_payments_and_duplicate(self):
        bill = self.env['account.move'].create(self.bill_values())
        bill.action_post()
        self.assertEqual(bill.amount_residual, 1000)
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.env['account.move'].create(self.bill_values())
            self.env.flush_all()

        def register(amount, date, reference):
            return self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=bill.ids).create({
                    'journal_id': self.cash.id, 'amount': amount,
                    'payment_date': date, 'communication': reference,
                    'payment_difference_handling': 'open', 'sat_vendor_intent_ref': reference,
                })
        first = register(300, '2026-12-02', 'TEST-PAY-1')
        first_payment = first._create_payments()
        self.assertEqual(bill.amount_residual, 700)
        self.assertEqual(first._create_payments(), first_payment)
        recreated = register(300, '2026-12-02', 'TEST-PAY-1')
        self.assertNotEqual(first.id, recreated.id)
        self.assertEqual(recreated._create_payments(), first_payment)
        self.assertEqual(bill.amount_residual, 700)
        changed = register(301, '2026-12-02', 'TEST-PAY-1')
        with self.assertRaises(ValidationError):
            changed._create_payments()
        self.assertEqual(bill.amount_residual, 700)
        second = register(200, '2026-12-03', 'TEST-CHEQUE-2')
        second_payment = second._create_payments()
        self.assertEqual(bill.amount_residual, 500)
        self.assertEqual(bill.payment_state, 'partial')
        self.assertEqual(bill._get_reconciled_payments(), first_payment | second_payment)
        self.assertEqual(second_payment.memo, 'TEST-CHEQUE-2')
        self.assertEqual(bill.invoice_date_due, fields.Date.to_date('2026-12-20'))
        self.assertEqual(second_payment.date, fields.Date.to_date('2026-12-03'))


    def test_supplier_receipt_invoice_and_two_payments(self):
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.company.id)], limit=1)
        material = self.env['product.product'].create({
            'name': 'Synthetic pigment', 'type': 'consu', 'is_storable': True,
            'sat_raw_material': True, 'purchase_ok': True, 'sale_ok': False,
            'purchase_method': 'receive', 'company_id': self.company.id,
            'property_account_expense_id': self.expense.id,
        })
        employee = self.env['hr.employee'].create({
            'name': 'Synthetic material receiver', 'company_id': self.company.id})
        order = self.env['purchase.order'].create({
            'partner_id': self.supplier.id, 'currency_id': self.lkr.id,
            'company_id': self.company.id, 'picking_type_id': warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': material.id, 'product_qty': 10,
                'product_uom_id': material.uom_id.id, 'price_unit': 100,
                'date_planned': fields.Datetime.now(), 'tax_ids': [Command.clear()],
            })],
        })
        order.button_confirm()
        with self.assertRaises(UserError):
            order.action_create_invoice()
        picking = order.picking_ids
        picking.move_ids.quantity = 10
        picking.move_ids.picked = True
        picking.write({
            'sat_delivery_note': 'TEST-PIGMENT-DELIVERY',
            'sat_supplier_representative': 'Synthetic representative',
            'sat_receiving_employee_id': employee.id,
        })
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(order.order_line.qty_received, 10)
        order.action_create_invoice()
        bill = order.invoice_ids
        self.assertEqual(len(bill), 1)
        bill.write({'invoice_date': '2026-12-01', 'ref': 'TEST-SUPPLIER-BILL'})
        bill.action_post()
        self.assertEqual(bill.amount_total, 1000)
        with self.assertRaises(UserError):
            order.action_create_invoice()
        self.assertEqual(len(order.invoice_ids), 1)

        payments = self.env['account.payment']
        for amount, balance, memo in [(250, 750, 'TEST-CASH'), (300, 450, 'TEST-CHEQUE')]:
            wizard = self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=bill.ids).create({
                    'journal_id': self.cash.id, 'amount': amount,
                    'communication': memo, 'payment_difference_handling': 'open',
                    'sat_vendor_intent_ref': memo,
                })
            payments |= wizard._create_payments()
            self.assertEqual(bill.amount_residual, balance)
        self.assertEqual(bill._get_reconciled_payments(), payments)
        self.assertEqual(bill.payment_state, 'partial')


    def _standalone_material_bill(self, currency):
        material = self.env['product.product'].create({
            'name': 'Synthetic titanium', 'type': 'consu', 'is_storable': True,
            'sat_raw_material': True, 'purchase_ok': True, 'sale_ok': False,
            'company_id': self.company.id, 'property_account_expense_id': self.expense.id,
        })
        values = self.bill_values()
        values.update({
            'currency_id': currency.id, 'sat_utility_account_id': False,
            'sat_billing_month': False, 'ref': 'TEST-MATERIAL-BILL',
            'invoice_line_ids': [Command.create({
                'product_id': material.id, 'quantity': 1, 'price_unit': 1000,
                'account_id': self.expense.id, 'tax_ids': [Command.clear()],
            })],
        })
        return self.env['account.move'].create(values)

    def _vendor_wizard(self, bill, reference, amount=200, **extra):
        return self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({
                'journal_id': self.cash.id, 'amount': amount,
                'payment_date': '2026-12-03', 'communication': 'Synthetic voucher',
                'payment_difference_handling': 'open',
                'sat_vendor_intent_ref': reference, **extra,
            })

    def test_standalone_material_currency_and_payment(self):
        usd = self.env.ref('base.USD')
        usd.active = True
        foreign = self._standalone_material_bill(usd)
        self.assertFalse(foreign.invoice_line_ids.purchase_line_id)
        with self.assertRaises(ValidationError):
            foreign.action_post()
        self.assertEqual(foreign.state, 'draft')
        bill = self._standalone_material_bill(self.lkr)
        bill.action_post()
        with self.assertRaises(ValidationError):
            self._vendor_wizard(bill, 'TEST-FOREIGN', currency_id=usd.id)._create_payments()
        self.assertEqual(bill.amount_residual, 1000)
        self.assertFalse(bill._get_reconciled_payments())
        payment = self._vendor_wizard(bill, 'TEST-LKR')._create_payments()
        self.assertEqual(payment.currency_id, self.lkr)
        self.assertEqual(bill.amount_residual, 800)

    def test_persisted_defaults_cannot_forge_vendor_payment_metadata(self):
        defaults = self.env['ir.default']
        for field in ('sat_vendor_request_key', 'sat_vendor_intent_ref', 'sat_vendor_intent_hash'):
            defaults.set('account.payment', field, 'forged', company_id=self.company.id)
        payment = self.env['account.payment'].create({
            'payment_type': 'outbound', 'partner_type': 'supplier',
            'partner_id': self.supplier.id, 'amount': 100,
            'journal_id': self.cash.id, 'currency_id': self.lkr.id,
            'payment_method_line_id': self.cash.outbound_payment_method_line_ids[:1].id,
        })
        self.assertFalse(payment.sat_vendor_request_key)
        self.assertFalse(payment.sat_vendor_intent_ref)
        self.assertFalse(payment.sat_vendor_intent_hash)
        bill = self._standalone_material_bill(self.lkr)
        bill.action_post()
        actual = self._vendor_wizard(bill, 'REAL-VOUCHER')._create_payments()
        self.assertEqual(actual.sat_vendor_intent_ref, 'REAL-VOUCHER')
        self.assertEqual(bill.amount_residual, 800)

    def test_vendor_intent_replay_conflict_and_new_partial(self):
        bill = self._standalone_material_bill(self.lkr)
        bill.action_post()
        with self.assertRaises(ValidationError):
            self._vendor_wizard(bill, False)._create_payments()
        first_wizard = self._vendor_wizard(bill, 'VOUCHER-001')
        action = first_wizard.action_create_payments()
        first = self.env['account.payment'].browse(action['res_id'])
        self.assertEqual(bill.amount_residual, 800)
        first_wizard.unlink()
        recreated = self._vendor_wizard(bill, ' voucher-001 ')
        self.assertEqual(recreated.action_create_payments()['res_id'], first.id)
        with self.assertRaises(ValidationError):
            self._vendor_wizard(bill, 'VOUCHER-001', amount=201)._create_payments()
        with self.assertRaises(ValidationError):
            self._vendor_wizard(bill, 'VOUCHER-001', payment_date='2026-12-04')._create_payments()
        other = self.env['account.move'].create(dict(self.bill_values(), ref='TEST-OTHER-BILL'))
        other.action_post()
        with self.assertRaises(ValidationError):
            self._vendor_wizard(other, 'VOUCHER-001')._create_payments()
        self.assertEqual(other.amount_residual, 1000)
        self.assertEqual(bill._get_reconciled_payments(), first)
        with self.assertRaises(AccessError):
            first.write({'sat_vendor_request_key': False})
        with self.assertRaises(UserError):
            first.unlink()
        second = self._vendor_wizard(bill, 'VOUCHER-002')._create_payments()
        self.assertNotEqual(second, first)
        self.assertEqual(bill.amount_residual, 600)
        self.assertEqual(bill._get_reconciled_payments(), first | second)
        with self.assertRaises(ValidationError):
            self._vendor_wizard(bill, 'VOUCHER-003', amount=601)._create_payments()
        self.assertEqual(bill.amount_residual, 600)

    def test_utility_company_isolation(self):
        other = self.env['res.company'].create({'name': 'Synthetic other utility company'})
        reader = new_test_user(self.env, login='sat_other_utility_test',
                               groups='base.group_user,account.group_account_invoice',
                               company_id=other.id, company_ids=[Command.set(other.ids)])
        with self.assertRaises(AccessError):
            self.utility.with_user(reader).with_context(allowed_company_ids=other.ids).read(['account_reference'])


@tagged('-at_install', 'post_install')
class TestPurchasingApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].search([
            ('company_id', '=', cls.env.company.id)], limit=1)
        cls.material = cls.env['product.product'].create({
            'name': 'Synthetic dolomite', 'type': 'consu', 'is_storable': True,
            'purchase_ok': True, 'sale_ok': False, 'sat_raw_material': True,
            'company_id': cls.env.company.id,
        })
        cls.env['stock.quant']._update_available_quantity(cls.material, cls.warehouse.lot_stock_id, 80)
        cls.env['stock.quant']._update_reserved_quantity(cls.material, cls.warehouse.lot_stock_id, 15)
        cls.worker = new_test_user(cls.env, login='sat_material_reader_test',
                                   groups='base.group_user,stock.group_stock_user')
        cls.other = new_test_user(cls.env, login='sat_material_denied_test', groups='base.group_user')

    def test_supplier_profile_purchase_order_and_history(self):
        self.env.ref('base.LKR').active = True
        buyer = new_test_user(self.env, login='sat_supplier_buyer_test',
                              groups='base.group_user,base.group_partner_manager,stock.group_stock_user,purchase.group_purchase_user')
        self.authenticate(buyer.login, buyer.login)
        options = self.url_open('/sat/api/purchasing/suppliers').json()
        def post(action, data):
            return self.url_open('/sat/api/purchasing/supplier-write/' + action, data={
                'csrf_token': options['csrf'], 'scope': options['scope'], 'payload': json.dumps(data)})
        data = {'requestKey': str(uuid4()), 'name': 'Synthetic purchasing supplier', 'phone': '0700000000', 'email': 'supplier@example.invalid'}
        response = post('supplier', data)
        self.assertEqual(response.status_code, 200, response.text)
        supplier = response.json()['result']
        self.assertEqual(post('supplier', data).json()['result']['id'], supplier['id'])
        self.assertEqual(post('supplier', dict(data, name='Changed')).status_code, 409)
        change = {'requestKey': str(uuid4()), 'supplierId': supplier['id'], 'name': supplier['name'],
                  'phone': '0710000000', 'email': supplier['email'],
                  'previous': {k: supplier[k] for k in ('name', 'phone', 'email')}}
        self.assertEqual(post('edit', change).status_code, 200)
        self.assertEqual(post('edit', change).json()['result']['phone'], '0710000000')
        self.assertEqual(post('edit', dict(change, phone='0720000000')).status_code, 409)
        order = {'requestKey': str(uuid4()), 'warehouseId': self.warehouse.id, 'supplierId': supplier['id'],
                 'date': '2026-12-07', 'expected': '2026-12-08', 'reference': 'SYNTH-PO',
                 'items': [{'productId': self.material.id, 'quantity': 10, 'price': '50.00'}]}
        response = post('purchase', order)
        self.assertEqual(response.status_code, 200, response.text)
        purchase = response.json()['result']
        self.assertEqual(purchase['state'], 'purchase')
        self.assertEqual(purchase['currency'], 'LKR')
        self.assertEqual(purchase['lines'][0]['quantity'], 10)
        self.assertEqual(purchase['lines'][0]['unitPrice'], 50)
        self.assertEqual(len(purchase['receipts']), 1)
        self.assertEqual(post('purchase', order).json()['result']['id'], purchase['id'])
        self.assertEqual(post('purchase', dict(order, reference='DIFFERENT')).status_code, 409)
        self.assertEqual(post('purchase', dict(order, requestKey=str(uuid4()), items=[{'productId': self.material.id, 'quantity': 0, 'price': '50'}])).status_code, 400)
        history = self.url_open('/sat/api/purchasing/supplier-history', params={'supplier_id': supplier['id']}).json()
        self.assertEqual([o['id'] for o in history['orders']], [purchase['id']])
        self.env.invalidate_all()
        self.assertEqual(self.env['purchase.order'].search_count([('sat_purchase_key', '=', order['requestKey'])]), 1)
        self.assertEqual(self.env['res.partner'].search_count([('sat_supplier_key', '=', data['requestKey'])]), 1)
        with self.assertRaises(AccessError):
            self.env['purchase.order'].browse(purchase['id']).write({'sat_purchase_key': 'changed'})
        self.authenticate(self.worker.login, self.worker.login)
        self.assertEqual(self.url_open('/sat/api/purchasing/suppliers').status_code, 403)

    def test_material_availability_and_roles(self):
        self.authenticate(self.worker.login, self.worker.login)
        response = self.url_open('/sat/api/purchasing', params={'warehouse_id': self.warehouse.id})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        row = next(r for r in data['rows'] if r['id'] == self.material.id)
        self.assertEqual(row['onHand'], 80)
        self.assertEqual(row['available'], 65)
        self.assertFalse(data['canPurchase'])
        self.assertFalse(data['canPay'])
        self.assertEqual(self.url_open('/sat/api/purchasing', params={'warehouse_id': 2147483647}).status_code, 404)

    def test_material_access_denied(self):
        self.authenticate(self.other.login, self.other.login)
        self.assertEqual(self.url_open('/sat/api/purchasing').status_code, 403)


    def test_daily_material_history(self):
        supplier = self.env['res.partner'].create({'name': 'Synthetic report supplier'})
        employee = self.env['hr.employee'].create({
            'name': 'Synthetic report receiver', 'company_id': self.env.company.id,
        })
        order = self.env['purchase.order'].create({
            'partner_id': supplier.id, 'currency_id': self.env.ref('base.LKR').id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': self.material.id, 'product_qty': 12,
                'product_uom_id': self.material.uom_id.id, 'price_unit': 10,
                'date_planned': fields.Datetime.now(),
            })],
        })
        order.button_confirm()
        picking = order.picking_ids
        picking.move_ids.quantity = 12
        picking.move_ids.picked = True
        picking.write({
            'sat_delivery_note': 'SYNTH-REPORT-RECEIPT',
            'sat_supplier_representative': 'Synthetic representative',
            'sat_receiving_employee_id': employee.id,
        })
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.authenticate(self.worker.login, self.worker.login)
        url = '/sat/api/purchasing/material-history'
        params = {'warehouse_id': self.warehouse.id}
        response = self.url_open(url, params=params)
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertEqual(report['day'], datetime.now(ZoneInfo('Asia/Colombo')).date().isoformat())
        rows = [row for row in report['rows'] if row['reference'] == picking.name]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['quantity'], 12)
        self.assertEqual(rows[0]['unit'], self.material.uom_id.name)
        self.assertEqual(rows[0]['destination'], self.warehouse.lot_stock_id.complete_name)
        self.assertEqual(self.url_open(url, params=dict(params, day='2000-01-01')).json()['count'], 0)
        self.assertEqual(self.url_open(url, params=dict(params, day='invalid')).status_code, 400)
        self.assertEqual(self.url_open(url, params={'warehouse_id': 2147483647}).status_code, 404)
        self.authenticate(self.other.login, self.other.login)
        self.assertEqual(self.url_open(url, params=params).status_code, 403)


    def test_operator_receives_partial_and_replays(self):
        self.env.ref('base.LKR').active = True
        buyer = new_test_user(self.env, login='sat_receipt_operator',
                              groups='base.group_user,stock.group_stock_user,purchase.group_purchase_user')
        supplier = self.env['res.partner'].create({'name': 'Synthetic receiving supplier'})
        employee = self.env['hr.employee'].create({
            'name': 'Synthetic receiving employee', 'company_id': self.env.company.id,
        })
        self.warehouse.in_type_id.create_backorder = 'ask'
        order = self.env['purchase.order'].create({
            'partner_id': supplier.id, 'currency_id': self.env.ref('base.LKR').id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': self.material.id, 'product_qty': 100,
                'product_uom_id': self.material.uom_id.id, 'price_unit': 10,
                'date_planned': fields.Datetime.now(),
            })],
        })
        order.button_confirm()
        picking = order.picking_ids
        self.authenticate(buyer.login, buyer.login)
        url = '/sat/api/purchasing/receipts'
        params = {'warehouse_id': self.warehouse.id}
        response = self.url_open(url, params=params)
        self.assertEqual(response.status_code, 200, response.text)
        options = response.json()
        selected = next(row for row in options['rows'] if row['id'] == picking.id)
        self.assertTrue(selected['canReceive'])
        entry = {'receiptId': picking.id, 'deliveryNote': 'SYNTH-OPERATOR-1',
                 'representative': 'Synthetic rep', 'employeeId': employee.id,
                 'quantities': {str(selected['moves'][0]['id']): 60}}
        def receive(data):
            return self.url_open('/sat/api/purchasing/receive', data={
                'csrf_token': options['csrf'], 'scope': options['scope'], 'payload': json.dumps(data),
            })
        self.assertEqual(receive(dict(entry, deliveryNote='')).status_code, 400)
        result = receive(entry)
        self.assertEqual(result.status_code, 200, result.text)
        receipt = result.json()
        self.assertEqual(receipt['state'], 'done')
        self.assertEqual(receipt['moves'][0]['quantity'], 60)
        self.assertEqual(receive(entry).json()['id'], picking.id)
        self.assertEqual(receive(dict(entry, deliveryNote='DIFFERENT')).status_code, 409)
        backorder, = receipt['backorders']
        second = self.url_open(url, params=dict(params, receipt_id=backorder['id'])).json()
        self.assertEqual(second['moves'][0]['ordered'], 40)
        self.assertEqual(second['deliveryNote'], '')
        result = receive(dict(entry, receiptId=second['id'], deliveryNote='SYNTH-OPERATOR-2',
                              quantities={str(second['moves'][0]['id']): 40}))
        self.assertEqual(result.status_code, 200, result.text)
        self.env.invalidate_all()
        self.assertEqual(order.order_line.qty_received, 100)
        self.assertEqual(len(order.picking_ids), 2)
        self.authenticate(self.worker.login, self.worker.login)
        self.assertEqual(self.url_open(url, params=params).status_code, 403)


@tagged('-at_install', 'post_install')
class TestExpensesApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lkr = cls.env.ref('base.LKR')
        cls.lkr.active = True
        cls.company = cls.env['res.company'].create({
            'name': 'Synthetic LKR accounting', 'currency_id': cls.lkr.id})
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        def account(code, kind, reconcile=False):
            return cls.env['account.account'].create({
                'name': code, 'code': code, 'account_type': kind,
                'company_ids': [Command.set(cls.company.ids)], 'reconcile': reconcile,
            })
        cls.payable = account('200000', 'liability_payable', True)
        cls.expense = account('600000', 'expense')
        cls.cash_account = account('100000', 'asset_cash')
        cls.purchase_journal = cls.env['account.journal'].create({
            'name': 'Synthetic purchases', 'code': 'SPUR', 'type': 'purchase',
            'company_id': cls.company.id,
        })
        cls.cash = cls.env['account.journal'].create({
            'name': 'Synthetic cash', 'code': 'SCAS', 'type': 'cash',
            'company_id': cls.company.id, 'default_account_id': cls.cash_account.id,
        })
        cls.cash.outbound_payment_method_line_ids.payment_account_id = cls.cash_account
        cls.supplier = cls.env['res.partner'].create({
            'name': 'Synthetic utility supplier', 'company_id': cls.company.id,
            'property_account_payable_id': cls.payable.id,
        })
        cls.utility = cls.env['saturday.utility.account'].create({
            'name': 'Synthetic water', 'kind': 'water', 'company_id': cls.company.id,
            'partner_id': cls.supplier.id, 'account_reference': 'TEST-UTILITY',
        })

        cls.product = cls.env['product.product'].create({
            'name': 'Synthetic utility expense', 'type': 'service', 'purchase_ok': True,
            'company_id': cls.company.id, 'property_account_expense_id': cls.expense.id,
            'supplier_taxes_id': [Command.clear()],
        })
        cls.operator = new_test_user(cls.env, login='sat_expenses_operator',
            groups='base.group_user,account.group_account_invoice', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])
        cls.manager = new_test_user(cls.env, login='sat_expenses_manager',
            groups='base.group_user,account.group_account_manager', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])
        cls.denied = new_test_user(cls.env, login='sat_expenses_denied',
            groups='base.group_user,stock.group_stock_user', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])

    def login(self, user):
        self.authenticate(user.login, user.login)
        response = self.url_open('/sat/api/expenses/options')
        self.assertEqual(response.status_code, 200, response.text)
        self.options = response.json()

    def write_expense(self, action, data):
        return self.url_open('/sat/api/expenses/write/' + action, data={
            'csrf_token': self.options['csrf'], 'scope': self.options['scope'], 'payload': json.dumps(data)})

    def committed(self, action, data):
        response = self.write_expense(action, data)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['result']

    def test_utility_account_bill_and_partial_full_payment(self):
        self.login(self.operator)
        self.assertFalse(self.options['canConfigure'])
        config = {'name': 'Synthetic additional utility', 'kind': 'electricity',
                  'reference': 'SYNTH-ACCOUNT', 'supplierId': self.supplier.id}
        self.assertEqual(self.write_expense('utility', config).status_code, 403)
        self.login(self.manager)
        self.assertTrue(self.options['canConfigure'])
        account = self.committed('utility', config)
        self.assertEqual(self.committed('utility', config)['id'], account['id'])
        self.login(self.operator)
        values = {'accountId': account['id'], 'productId': self.product.id, 'journalId': self.purchase_journal.id,
                  'month': '2026-12-01', 'date': '2026-12-01', 'due': '2026-12-20',
                  'reference': 'SYNTH-UTILITY-BILL', 'net': '1000.00'}
        bill = self.committed('bill', values)
        self.assertEqual(bill['state'], 'draft')
        self.assertEqual(bill['total'], 1000)
        self.assertEqual(self.committed('bill', values)['id'], bill['id'])
        self.assertEqual(self.write_expense('bill', dict(values, net='1100')).status_code, 409)
        post = {'billId': bill['id'], 'reference': values['reference'], 'date': values['date'],
                'due': values['due'], 'total': '1000.00'}
        bill = self.committed('post', post)
        self.assertEqual(bill['outstanding'], 1000)
        self.assertEqual(self.committed('post', post)['id'], bill['id'])
        pay = {'billId': bill['id'], 'amount': '300', 'date': '2026-12-02',
               'methodId': self.cash.outbound_payment_method_line_ids[:1].id, 'reference': 'SYNTH-PAY-1'}
        self.assertEqual(self.committed('payment', pay)['outstanding'], 700)
        self.assertEqual(self.committed('payment', pay)['outstanding'], 700)
        self.assertEqual(self.write_expense('payment', dict(pay, amount='301')).status_code, 409)
        final = dict(pay, amount='700', reference='SYNTH-PAY-2')
        self.assertEqual(self.committed('payment', final)['outstanding'], 0)
        self.assertEqual(self.committed('payment', final)['outstanding'], 0)
        history = self.url_open('/sat/api/expenses/bill/' + str(bill['id'])).json()
        self.assertEqual(len(history['payments']), 2)
        self.assertEqual(history['due'], values['due'])
        self.assertEqual(self.url_open('/sat/api/expenses/history?day=2026-12-01').status_code, 403)
        self.assertEqual(self.url_open('/sat/api/expenses/payment-report?day=2026-12-02').status_code, 403)
        self.login(self.manager)
        payments = self.url_open('/sat/api/expenses/payment-report?day=2026-12-02').json()['rows']
        self.assertEqual({p['reference']: p['amount'] for p in payments},
                         {'SYNTH-PAY-1': 300, 'SYNTH-PAY-2': 700})
        self.assertEqual(self.url_open('/sat/api/expenses/payment-report?day=2026-12-03').json()['rows'], [])
        self.assertEqual(self.url_open('/sat/api/expenses/payment-report?day=bad').status_code, 400)
        report = self.url_open('/sat/api/expenses/history?day=2026-12-01').json()
        self.assertIn(bill['id'], [row['id'] for row in report['rows']])
        self.authenticate(self.denied.login, self.denied.login)
        self.assertEqual(self.url_open('/sat/api/expenses/history').status_code, 403)


    def test_finance_only_operator_and_nine_utility_accounts(self):
        self.login(self.manager)
        for kind, count in [('water', 3), ('electricity', 5)]:
            for index in range(count):
                config = {'name': f'Synthetic {kind} {index}', 'kind': kind,
                          'reference': f'QA-{kind}-{index}', 'supplierId': self.supplier.id}
                created = self.committed('utility', config)
                self.assertEqual(self.committed('utility', config)['id'], created['id'])
        self.login(self.operator)
        self.assertFalse(self.options['canConfigure'])
        self.assertEqual(len(self.options['accounts']), 9)
        self.assertEqual(sum(a['kind'] == 'water' for a in self.options['accounts']), 4)
        self.assertEqual(sum(a['kind'] == 'electricity' for a in self.options['accounts']), 5)
        self.assertEqual(self.url_open('/sat/?area=purchasing').status_code, 200)
        self.assertEqual(self.url_open('/sat/').status_code, 403)
        response = self.url_open('/sat/api/purchasing')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data['canStock'])
        self.assertTrue(data['canPay'])
        self.assertEqual(data['rows'], [])
        self.assertEqual(data['warehouses'], [])
        for path in ['/sat/api/catalog', '/sat/api/purchasing/material-history',
                     '/sat/api/purchasing/receipts', '/sat/api/purchasing?warehouse_id=1']:
            self.assertEqual(self.url_open(path).status_code, 403, path)
