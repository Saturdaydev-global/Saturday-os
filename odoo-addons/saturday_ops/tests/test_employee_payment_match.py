from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestEmployeePaymentMatch(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        lkr = cls.env.ref('base.LKR')
        lkr.active = True
        cls.company = cls.env['res.company'].create({'name': 'Synthetic salary accounting', 'currency_id': lkr.id})
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))

        def account(code, kind, reconcile=False):
            return cls.env['account.account'].create({
                'name': code, 'code': code, 'account_type': kind,
                'company_ids': [Command.set(cls.company.ids)], 'reconcile': reconcile,
            })

        payable = account('200000', 'liability_payable', True)
        cash_account = account('100000', 'asset_cash')
        cls.cash = cls.env['account.journal'].create({
            'name': 'Synthetic salary cash', 'code': 'SCAS', 'type': 'cash',
            'company_id': cls.company.id, 'default_account_id': cash_account.id,
        })
        cls.cash.outbound_payment_method_line_ids.payment_account_id = cash_account
        cls.contact = cls.env['res.partner'].create({
            'name': 'Synthetic worker contact', 'company_id': cls.company.id,
            'property_account_payable_id': payable.id,
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Synthetic accounting worker', 'company_id': cls.company.id, 'work_contact_id': cls.contact.id,
        })
        cls.manager = new_test_user(cls.env, login='sat_hr_accounting_test',
                                    # Odoo Community account manager does not imply accounting readonly.
                                    groups='base.group_user,hr.group_hr_manager,account.group_account_manager,account.group_account_readonly',
                                    company_id=cls.company.id)
        cls.hr_only = new_test_user(cls.env, login='sat_hr_no_accounting',
                                    groups='base.group_user,hr.group_hr_manager', company_id=cls.company.id)

    def test_native_payment_match_and_reversal(self):
        manager_env = self.env(user=self.manager)
        payment = self.env['account.payment'].create({
            'partner_id': self.contact.id, 'partner_type': 'supplier', 'payment_type': 'outbound',
            'journal_id': self.cash.id, 'amount': 75.25, 'date': '2024-01-02',
        })
        advance = manager_env['sat.employee.advance'].create({
            'employee_id': self.employee.id, 'day': '2024-01-02', 'reference': 'ADV', 'amount_cents': 7525})
        match = manager_env['sat.employee.payment.match']
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            match._match('advance', advance.id, payment.id)
        payment.action_post()
        self.assertEqual(payment.state, 'paid')
        self.assertEqual(payment.move_id.state, 'posted')
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            match.with_user(self.hr_only)._match('advance', advance.id, payment.id)
        evidence = match._match('advance', advance.id, payment.id)
        self.assertEqual(match._match('advance', advance.id, payment.id), evidence)
        wage = manager_env['sat.employee.wage'].create({
            'employee_id': self.employee.id, 'day': '2024-01-02', 'base_cents': 10000})
        settlement = manager_env['sat.employee.settlement'].create({
            'wage_id': wage.id, 'day': '2024-01-02', 'reference': 'PAY', 'paid_cents': 7525})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            match._match('settlement', settlement.id, payment.id)
        other_payment = self.env['account.payment'].create({
            'partner_id': self.contact.id, 'partner_type': 'supplier', 'payment_type': 'outbound',
            'journal_id': self.cash.id, 'amount': 75.25, 'date': '2024-01-02',
        })
        other_payment.action_post()
        salary_evidence = match._match('settlement', settlement.id, other_payment.id)
        self.assertEqual(salary_evidence.move_id, other_payment.move_id)
        self.assertEqual(match._match('settlement', settlement.id, other_payment.id), salary_evidence)
        corrections = manager_env['sat.employee.correction']
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            corrections._correct('advance', advance.id, 'PREMATURE', 'Not reversed')
        reverse = payment.move_id._reverse_moves([{'date': payment.date}], cancel=True)
        self.assertEqual(reverse.state, 'posted')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            evidence._check_payment(advance, payment)
        audit = corrections._correct('advance', advance.id, 'VOID', 'Full reversal posted in native Accounting')
        self.assertEqual(audit.native_reversal_id, reverse)
        self.assertTrue(advance.voided)
        self.assertEqual(advance.remaining_cents, 0)
        self.assertEqual(evidence.payment_id, payment)
        self.assertEqual(corrections._correct('advance', advance.id, 'VOID',
                                              'Full reversal posted in native Accounting'), audit)
