from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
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
                    'payment_difference_handling': 'open',
                })
        first = register(300, '2026-12-02', 'TEST-PAY-1')
        first_payment = first._create_payments()
        self.assertEqual(bill.amount_residual, 700)
        with self.assertRaises((IntegrityError, UserError, ValidationError)), self.env.cr.savepoint():
            first._create_payments()
            self.env.flush_all()
        self.assertEqual(bill.amount_residual, 700)
        second = register(200, '2026-12-03', 'TEST-CHEQUE-2')
        second_payment = second._create_payments()
        self.assertEqual(bill.amount_residual, 500)
        self.assertEqual(bill.payment_state, 'partial')
        self.assertEqual(bill._get_reconciled_payments(), first_payment | second_payment)
        self.assertEqual(second_payment.memo, 'TEST-CHEQUE-2')
        self.assertEqual(bill.invoice_date_due, fields.Date.to_date('2026-12-20'))
        self.assertEqual(second_payment.date, fields.Date.to_date('2026-12-03'))
