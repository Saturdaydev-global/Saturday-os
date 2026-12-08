from uuid import uuid4

from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestEmployeeDirectory(HttpCase):
    def test_management_replay_archive_and_isolation(self):
        company = self.env.company
        manager = new_test_user(self.env, login='directory_manager',
                                groups='base.group_user,hr.group_hr_manager', company_id=company.id)
        supervisor = new_test_user(self.env, login='directory_supervisor',
                                   groups='base.group_user,hr_attendance.group_hr_attendance_user', company_id=company.id)
        foreign = self.env['res.company'].create({'name': 'Directory foreign company'})
        outsider = self.env['hr.employee'].with_company(foreign).create({
            'name': 'Directory foreign worker', 'company_id': foreign.id})
        self.authenticate(supervisor.login, supervisor.login)
        self.assertEqual(self.url_open('/sat/api/employees/directory').status_code, 403)
        self.authenticate(manager.login, manager.login)
        url = '/sat/api/employees/directory'
        data = self.url_open(url, params={'query': 'Directory foreign worker', 'status': 'all'}).json()
        self.assertEqual(data['rows'], [])
        body = {'csrf_token': data['csrf'], 'name': 'Directory synthetic worker', 'request_key': str(uuid4())}
        first = self.url_open(url + '/save', data=body)
        self.assertEqual(first.status_code, 200, first.text)
        employee = first.json()
        self.assertEqual(self.url_open(url + '/save', data=body).json()['id'], employee['id'])
        self.assertEqual(self.url_open(url + '/save', data={**body, 'name': 'Different'}).status_code, 409)
        self.assertEqual(self.url_open(url + '/save', data={**body, 'employee_id': outsider.id}).status_code, 404)
        update = {**body, 'employee_id': employee['id'], 'revision': employee['revision'],
                  'name': 'Directory renamed worker', 'active': 'false'}
        result = self.url_open(url + '/save', data=update)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertFalse(result.json()['active'])
        self.assertEqual(self.url_open(url + '/save', data=update).json()['id'], employee['id'])
        self.assertEqual(self.url_open(url, params={'query': 'Directory renamed worker'}).json()['rows'], [])
        rows = self.url_open(url, params={'query': 'Directory renamed worker', 'status': 'inactive'}).json()['rows']
        self.assertEqual([r['id'] for r in rows], [employee['id']])
        self.assertEqual(self.url_open(url + '/save', data={**update, 'revision': 'stale', 'active': 'true'}).status_code, 409)
        restored = self.url_open(url + '/save', data={**update, 'revision': result.json()['revision'], 'active': 'true'})
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertTrue(restored.json()['active'])
        native = self.env['hr.employee'].browse(employee['id'])
        self.assertEqual(native.name, 'Directory renamed worker')
