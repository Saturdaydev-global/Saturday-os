from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestEmployeeWages(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.manager = new_test_user(cls.env, login='sat_payroll_test',
                                    groups='base.group_user,hr.group_hr_manager', company_id=company.id)
        cls.supervisor = new_test_user(cls.env, login='sat_payroll_denied',
                                       groups='base.group_user,hr_attendance.group_hr_attendance_user',
                                       company_id=company.id)
        cls.employee = cls.env['hr.employee'].create({'name': 'Synthetic Wage Worker', 'company_id': company.id})
        cls.other = cls.env['hr.employee'].create({'name': 'Synthetic Other Wage Worker', 'company_id': company.id})

    def test_approved_amounts_and_cross_period_advance(self):
        self.authenticate(self.manager.login, self.manager.login)
        report = self.url_open('/sat/api/employees/wages', params={'employee_id': self.employee.id}).json()
        common = {'csrf_token': report['csrf'], 'employee_id': self.employee.id}

        def record(**values):
            return self.url_open('/sat/api/employees/wages/record', data={**common, **values})

        advance = record(kind='advance', day='2024-01-01', reference='ADV-1', advance='1200.50')
        self.assertEqual(advance.status_code, 200, advance.text)
        advance_id = advance.json()['id']
        self.assertEqual(record(kind='advance', day='2024-01-01', reference='adv-1', advance='1200.50').json()['id'], advance_id)
        first = record(kind='wage', day='2024-01-02', base='2000', overtime_hours='2', overtime='500')
        second = record(kind='wage', day='2024-02-02', base='2000')
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        wage_id = first.json()['id']
        payment = {'kind': 'settlement', 'day': '2024-01-03', 'reference': 'PAY-1',
                   'wage_id': wage_id, 'payment': '1200', 'advance_id': advance_id, 'deduction': '500.25'}
        paid = record(**payment)
        self.assertEqual(paid.status_code, 200, paid.text)
        self.assertEqual(record(**payment).json(), paid.json())
        self.assertEqual(record(**{**payment, 'payment': '1201'}).status_code, 400)
        self.assertEqual(record(kind='settlement', day='2024-02-03', reference='PAY-2',
                                wage_id=second.json()['id'], payment='1000',
                                advance_id=advance_id, deduction='700.25').status_code, 200)
        over = record(kind='settlement', day='2024-02-04', reference='PAY-3',
                      wage_id=second.json()['id'], advance_id=advance_id, deduction='0.01')
        self.assertEqual(over.status_code, 400, over.text)
        overpay = record(kind='settlement', day='2024-01-04', reference='PAY-4',
                         wage_id=wage_id, payment='800')
        self.assertEqual(overpay.status_code, 400, overpay.text)
        report = self.url_open('/sat/api/employees/wages', params={'employee_id': self.employee.id}).json()
        self.assertEqual(report['advances'][0]['remaining'], 0)
        self.assertEqual(report['outstanding'], 109950)
        self.assertEqual(len(report['settlements']), 2)
        self.assertEqual(report['wages'][1]['paid'], 120000)
        self.assertEqual(report['wages'][1]['deducted'], 50025)

    def test_salary_access_denied(self):
        self.authenticate(self.supervisor.login, self.supervisor.login)
        self.assertEqual(self.url_open('/sat/api/employees/wages').status_code, 403)
        with self.assertRaises(AccessError):
            self.env['sat.employee.wage'].with_user(self.supervisor).search([])
        with self.assertRaises(AccessError):
            self.env['sat.employee.advance'].with_user(self.supervisor).create({
                'employee_id': self.employee.id, 'day': '2024-01-01', 'reference': 'NO', 'amount_cents': 1})

    def test_native_orm_cannot_change_or_overallocate(self):
        wage = self.env['sat.employee.wage'].with_user(self.manager).create({
            'employee_id': self.employee.id, 'day': '2024-01-01', 'base_cents': 10000})
        advance = self.env['sat.employee.advance'].with_user(self.manager).create({
            'employee_id': self.other.id, 'day': '2024-01-01', 'reference': 'OTHER', 'amount_cents': 10000})
        with self.assertRaises(AccessError):
            wage.write({'base_cents': 20000})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env['sat.employee.settlement'].with_user(self.manager).create({
                'wage_id': wage.id, 'day': '2024-01-02', 'reference': 'WRONG',
                'advance_id': advance.id, 'deduction_cents': 100})
        self.assertEqual(wage.outstanding_cents, 10000)
