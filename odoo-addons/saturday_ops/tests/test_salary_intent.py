from uuid import uuid4

from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestSalaryIntent(HttpCase):
    def test_staged_request_recovery_and_isolation(self):
        env = self.env
        company = env.company
        manager = new_test_user(env, login='intent_manager', groups='base.group_user,hr.group_hr_manager',
                                company_id=company.id)
        other = new_test_user(env, login='intent_other', groups='base.group_user,hr.group_hr_manager',
                              company_id=company.id)
        employee = env['hr.employee'].create({'name': 'Intent synthetic worker', 'company_id': company.id})
        url = '/sat/api/employees/wages/intent'
        self.authenticate(manager.login, manager.login)
        status = self.url_open(url).json()
        key = str(uuid4())
        body = {'csrf_token': status['csrf'], 'account_scope': status['scope'], 'request_key': key}
        request = {**body, 'action': 'record', 'kind': 'wage', 'employee_id': employee.id,
                   'day': '2024-02-01', 'base': '100.25', 'overtime_hours': '2', 'overtime': '30.50'}
        staged = self.url_open(url + '/stage', data=request)
        self.assertEqual(staged.status_code, 200, staged.text)
        self.assertEqual(staged.json()['intent']['state'], 'pending')
        self.assertEqual(env['sat.employee.wage'].search_count([('employee_id', '=', employee.id)]), 0)
        self.assertEqual(self.url_open(url + '/stage', data=request).json(), staged.json())
        self.assertEqual(self.url_open(url + '/stage', data={**request, 'base': '999'}).status_code, 409)
        self.assertEqual(self.url_open(url + '/stage', data={**request, 'request_key': str(uuid4())}).status_code, 409)
        self.authenticate(other.login, other.login)
        outsider = self.url_open(url, params={'key': key}).json()
        self.assertIsNone(outsider['intent'])
        self.assertEqual(self.url_open(url + '/commit', data={
            'csrf_token': outsider['csrf'], 'account_scope': status['scope'], 'request_key': key}).status_code, 403)
        self.authenticate(manager.login, manager.login)
        recovered = self.url_open(url).json()
        self.assertEqual(recovered['intent']['key'], key)
        body['csrf_token'] = recovered['csrf']
        committed = self.url_open(url + '/commit', data=body)
        self.assertEqual(committed.status_code, 200, committed.text)
        receipt = committed.json()['intent']
        self.assertEqual(receipt['state'], 'done')
        self.assertIsNone(receipt['payload'])
        self.assertEqual(self.url_open(url + '/commit', data=body).json(), committed.json())
        wage = env['sat.employee.wage'].browse(receipt['receiptId'])
        self.assertEqual(wage.gross_cents, 13075)
        self.assertEqual(env['sat.employee.wage'].search_count([('employee_id', '=', employee.id)]), 1)
        new_key = str(uuid4())
        bad = {**request, 'csrf_token': recovered['csrf'], 'request_key': new_key, 'base': '999'}
        self.assertEqual(self.url_open(url + '/stage', data=bad).status_code, 200)
        rejected = self.url_open(url + '/commit', data={**body, 'request_key': new_key}).json()['intent']
        self.assertEqual(rejected['state'], 'rejected')
        self.assertIsNone(rejected['payload'])
        self.assertEqual(wage.gross_cents, 13075)
        invalid_key = str(uuid4())
        invalid = {**request, 'csrf_token': recovered['csrf'], 'request_key': invalid_key, 'day': 'invalid'}
        self.assertEqual(self.url_open(url + '/stage', data=invalid).status_code, 200)
        rejected = self.url_open(url + '/commit', data={**body, 'request_key': invalid_key}).json()['intent']
        self.assertEqual(rejected['state'], 'rejected')
        discard_key = str(uuid4())
        new = {**request, 'csrf_token': recovered['csrf'], 'request_key': discard_key, 'day': '2024-02-02'}
        self.assertEqual(self.url_open(url + '/stage', data=new).status_code, 200)
        discarded = self.url_open(url + '/discard', data={**body, 'request_key': discard_key}).json()['intent']
        self.assertEqual(discarded['state'], 'rejected')
        self.assertEqual(self.url_open(url + '/commit', data={**body, 'request_key': discard_key}).json()['intent'], discarded)
        self.assertEqual(env['sat.employee.wage'].search_count([('employee_id', '=', employee.id)]), 1)
