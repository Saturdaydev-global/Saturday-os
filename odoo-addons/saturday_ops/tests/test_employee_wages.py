from datetime import date, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from odoo.addons.saturday_ops.models import employee_wages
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

    def test_default_context_cannot_void_new_salary_records(self):
        wage = self.env['sat.employee.wage'].with_user(self.manager).create({
            'employee_id': self.employee.id, 'day': '2024-01-01', 'base_cents': 10000})
        advance = self.env['sat.employee.advance'].with_user(self.manager).with_context(
            default_voided=True).create({
                'employee_id': self.employee.id, 'day': '2024-01-01',
                'reference': 'DEFAULT-ADV', 'amount_cents': 4000})
        self.assertFalse(advance.voided)
        self.assertEqual(advance.remaining_cents, 4000)
        settlement = self.env['sat.employee.settlement'].with_user(self.manager).with_context(
            default_voided=True).create({
                'wage_id': wage.id, 'day': '2024-01-02', 'reference': 'DEFAULT-PAY',
                'paid_cents': 3000, 'advance_id': advance.id, 'deduction_cents': 1000})
        self.assertFalse(settlement.voided)
        self.assertEqual(wage.outstanding_cents, 6000)
        self.assertEqual(advance.remaining_cents, 3000)

    def test_historical_selector_and_colombo_midnight(self):
        wages = self.env['sat.employee.wage'].with_user(self.manager)
        advances = self.env['sat.employee.advance'].with_user(self.manager)
        first = date(2024, 1, 1)
        wages.create([{'employee_id': self.employee.id, 'day': first + timedelta(days=n),
                       'base_cents': 1000} for n in range(101)])
        advances.create([{'employee_id': self.employee.id, 'day': first + timedelta(days=n),
                          'reference': f'ADV-{n:03}', 'amount_cents': 1000} for n in range(101)])
        self.authenticate(self.manager.login, self.manager.login)
        report = self.url_open('/sat/api/employees/wages', params={'employee_id': self.employee.id, 'page': 2}).json()
        self.assertEqual(len(report['openWages']), 100)
        self.assertEqual(len(report['openAdvances']), 100)
        self.assertNotIn('2024-01-01', [row['day'] for row in report['openWages']])
        self.assertNotIn('ADV-000', [row['reference'] for row in report['openAdvances']])
        common = {'csrf_token': report['csrf'], 'employee_id': self.employee.id}
        response = self.url_open('/sat/api/employees/wages/record', data={
            **common, 'kind': 'settlement', 'day': '2024-06-01', 'reference': 'HIST-1',
            'wage_day': '2024-01-01', 'advance_reference': 'ADV-000', 'deduction': '10'})
        self.assertEqual(response.status_code, 200, response.text)
        filtered = self.url_open('/sat/api/employees/wages', params={
            'employee_id': self.employee.id, 'start': '2024-01-01', 'end': '2024-01-01'}).json()
        self.assertEqual(filtered['count'], 1)
        self.assertEqual(filtered['outstanding'], 0)
        self.assertEqual(filtered['advances'][0]['remaining'], 0)
        self.assertEqual(len(filtered['openWages']), 100)
        with patch.object(employee_wages, 'datetime') as clock:
            clock.now.return_value = datetime(2024, 12, 7, 0, 30, tzinfo=ZoneInfo('Asia/Colombo'))
            response = self.url_open('/sat/api/employees/wages/record', data={
                **common, 'kind': 'wage', 'day': '2024-12-07', 'base': '12.50'})
            self.assertEqual(response.status_code, 200, response.text)
            future = self.url_open('/sat/api/employees/wages/record', data={
                **common, 'kind': 'wage', 'day': '2024-12-08', 'base': '12.50'})
            self.assertEqual(future.status_code, 400, future.text)

    def test_correction_replay_and_restored_balances(self):
        self.authenticate(self.manager.login, self.manager.login)
        report = self.url_open('/sat/api/employees/wages', params={'employee_id': self.employee.id}).json()
        common = {'csrf_token': report['csrf'], 'employee_id': self.employee.id}

        def submit(action, **data):
            return self.url_open('/sat/api/employees/wages/' + action, data={**common, **data})

        wage = submit('record', kind='wage', day='2024-01-01', base='100').json()['id']
        advance = submit('record', kind='advance', day='2024-01-01', reference='ADV', advance='60').json()['id']
        settlement = submit('record', kind='settlement', day='2024-01-02', reference='PAY',
                            wage_id=wage, advance_id=advance, payment='20', deduction='50').json()['id']
        bad = submit('correct', kind='wage', record_id=wage, reference='BAD', reason='Too low', base='69')
        self.assertEqual(bad.status_code, 400, bad.text)
        bad = submit('correct', kind='advance', record_id=advance, reference='BAD-ADV', reason='Erroneous')
        self.assertEqual(bad.status_code, 400, bad.text)
        correction = {'kind': 'settlement', 'record_id': settlement, 'reference': 'VOID-PAY',
                      'reason': 'Incorrect recording; no payment occurred'}
        void = submit('correct', **correction)
        self.assertEqual(void.status_code, 200, void.text)
        self.assertEqual(submit('correct', **correction).json(), void.json())
        self.assertEqual(submit('correct', **{**correction, 'reason': 'Different'}).status_code, 400)
        report = self.url_open('/sat/api/employees/wages', params={'employee_id': self.employee.id}).json()
        self.assertEqual(report['outstanding'], 10000)
        self.assertEqual(report['advances'][0]['remaining'], 6000)
        self.assertTrue(report['settlements'][0]['voided'])
        corrected = submit('correct', kind='wage', record_id=wage, reference='FIX-WAGE',
                           reason='Approved correction', base='90', overtime_hours='1', overtime='5')
        self.assertEqual(corrected.status_code, 200, corrected.text)
        self.assertEqual(submit('correct', kind='advance', record_id=advance, reference='VOID-ADV',
                                reason='Not issued').status_code, 200)
        report = self.url_open('/sat/api/employees/wages', params={'employee_id': self.employee.id}).json()
        self.assertEqual(report['outstanding'], 9500)
        self.assertEqual(report['advances'][0]['remaining'], 0)
        self.assertEqual(report['correctionCount'], 3)
        self.assertEqual(report['unmatchedAdvances'], 0)
        self.assertEqual(report['unmatchedPayments'], 0)
        self.assertEqual(submit('record', kind='advance', day='2024-01-01', reference='ADV', advance='60').status_code, 400)
        self.assertEqual(submit('record', kind='settlement', day='2024-01-02', reference='PAY',
                                wage_id=wage, advance_id=advance, payment='20', deduction='50').status_code, 400)
        self.assertEqual(report['corrections'][1]['before'], '10000/0/0')
        self.assertEqual(report['corrections'][1]['after'], '9000/1/500')
        self.assertEqual(submit('record', kind='settlement', day='2024-01-03', reference='PAY-2',
                                wage_id=wage, advance_id=advance, deduction='1').status_code, 400)
        self.authenticate(self.supervisor.login, self.supervisor.login)
        self.assertEqual(self.url_open('/sat/api/employees/wages').status_code, 403)

    def test_cross_company_salary_records(self):
        foreign_company = self.env['res.company'].create({'name': 'Synthetic other salary company'})
        foreign_env = self.env(context=dict(self.env.context, allowed_company_ids=[foreign_company.id]))
        foreign_employee = foreign_env['hr.employee'].create({
            'name': 'Synthetic foreign salary worker', 'company_id': foreign_company.id})
        foreign_wage = foreign_env['sat.employee.wage'].create({
            'employee_id': foreign_employee.id, 'day': '2024-01-01', 'base_cents': 10000})
        self.authenticate(self.manager.login, self.manager.login)
        report = self.url_open('/sat/api/employees/wages', params={'employee_id': self.employee.id}).json()
        common = {'csrf_token': report['csrf'], 'employee_id': self.employee.id}
        self.assertEqual(self.url_open('/sat/api/employees/wages', params={
            'employee_id': foreign_employee.id}).status_code, 404)
        self.assertEqual(self.url_open('/sat/api/employees/wages/record', data={
            **common, 'kind': 'settlement', 'wage_id': foreign_wage.id, 'day': '2024-01-02',
            'reference': 'FOREIGN', 'payment': '10'}).status_code, 400)
        self.assertEqual(self.url_open('/sat/api/employees/wages/correct', data={
            **common, 'kind': 'wage', 'record_id': foreign_wage.id, 'reference': 'FOREIGN-FIX',
            'reason': 'Wrong company', 'base': '1'}).status_code, 400)
        self.assertEqual(self.env['sat.employee.wage'].with_user(self.manager).search_count([
            ('id', '=', foreign_wage.id)]), 0)

    def test_factory_summary_filters_and_exact_current_balances(self):
        wages = self.env['sat.employee.wage'].with_user(self.manager)
        advances = self.env['sat.employee.advance'].with_user(self.manager)
        settlements = self.env['sat.employee.settlement'].with_user(self.manager)
        first = wages.create({'employee_id': self.employee.id, 'day': '2024-01-02',
                              'base_cents': 10001, 'overtime_hours': 1, 'overtime_cents': 2001})
        wages.create({'employee_id': self.employee.id, 'day': '2024-02-02', 'base_cents': 9000})
        wages.create({'employee_id': self.other.id, 'day': '2024-01-02', 'base_cents': 3000})
        advance = advances.create({'employee_id': self.employee.id, 'day': '2023-12-01',
                                   'reference': 'SUMMARY-ADV', 'amount_cents': 5000})
        settlements.create({'wage_id': first.id, 'day': '2024-02-03', 'reference': 'SUMMARY-PAY',
                            'paid_cents': 3001, 'advance_id': advance.id, 'deduction_cents': 1001})
        self.other.active = False
        self.authenticate(self.manager.login, self.manager.login)
        params = {'query': 'Wage Worker', 'start': '2024-01-01', 'end': '2024-01-31'}
        result = self.url_open('/sat/api/employees/wages', params=params)
        self.assertEqual(result.status_code, 200, result.text)
        summary = result.json()['summary']
        self.assertEqual(summary['count'], 2)
        self.assertEqual(summary['totals'], {'gross': 15002, 'paid': 3001, 'deducted': 1001,
                                             'outstanding': 11000, 'advanceRemaining': 3999})
        rows = {row['id']: row for row in summary['rows']}
        self.assertFalse(rows[self.other.id]['active'])
        self.assertEqual(rows[self.employee.id]['outstanding'], 8000)
        next_page = self.url_open('/sat/api/employees/wages', params={**params, 'page': 2}).json()['summary']
        self.assertEqual(next_page['rows'], [])
        self.assertEqual(next_page['totals'], summary['totals'])
        self.assertEqual(self.url_open('/sat/api/employees/wages', params={
            **params, 'start': '2024-03-01'}).status_code, 400)
        self.authenticate(self.supervisor.login, self.supervisor.login)
        self.assertEqual(self.url_open('/sat/api/employees/wages', params=params).status_code, 403)
