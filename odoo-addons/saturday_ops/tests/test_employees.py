from uuid import uuid4

from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestEmployeeApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.supervisor = new_test_user(
            cls.env, login='sat_attendance_test',
            groups='base.group_user,hr_attendance.group_hr_attendance_user',
            company_id=company.id)
        cls.other = new_test_user(cls.env, login='sat_no_attendance', groups='base.group_user',
                                  company_id=company.id)
        cls.employee = cls.env['hr.employee'].create({'name': 'Synthetic Worker', 'company_id': company.id})
        other_company = cls.env['res.company'].create({'name': 'Synthetic Other Factory'})
        cls.foreign = cls.env['hr.employee'].with_company(other_company).create({
            'name': 'Synthetic Foreign Worker', 'company_id': other_company.id})

    def test_arrival_departure_replay(self):
        self.authenticate(self.supervisor.login, self.supervisor.login)
        response = self.url_open('/sat/api/employees', params={'query': self.employee.name})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual([r['id'] for r in data['rows']], [self.employee.id])
        body = {'csrf_token': data['csrf'], 'employee_id': self.employee.id,
                'action': 'arrival', 'request_key': str(uuid4()), 'scope': data['scope']}
        first = self.url_open('/sat/api/employees/attendance', data=body)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()['scope'], data['scope'])
        self.assertEqual(first.json()['requestKey'], body['request_key'])
        self.assertEqual(self.url_open('/sat/api/employees/attendance', data={**body, 'scope': '0' * 64}).status_code, 403)
        attendance_id = first.json()['id']
        self.assertEqual(self.url_open('/sat/api/employees/attendance', data=body).json()['id'], attendance_id)
        conflict_key = str(uuid4())
        conflicting = self.url_open('/sat/api/employees/attendance', data={**body, 'request_key': conflict_key})
        self.assertEqual(conflicting.status_code, 409)
        self.assertTrue(conflicting.json()['rejected'])
        self.assertEqual(conflicting.json()['scope'], data['scope'])
        self.assertEqual(conflicting.json()['requestKey'], conflict_key)
        self.assertEqual(conflicting.json()['employeeId'], self.employee.id)
        departure = {**body, 'action': 'departure', 'attendance_id': attendance_id}
        finished = self.url_open('/sat/api/employees/attendance', data=departure)
        self.assertEqual(finished.status_code, 200, finished.text)
        self.assertTrue(finished.json()['departure'])
        self.assertEqual(self.url_open('/sat/api/employees/attendance', data=departure).json(), finished.json())
        self.assertEqual(self.url_open('/sat/api/employees/attendance', data=body).json()['id'], attendance_id)
        self.assertEqual(self.env['hr.attendance'].search_count([('employee_id', '=', self.employee.id)]), 1)

    def test_denied_and_company_isolation(self):
        self.authenticate(self.other.login, self.other.login)
        self.assertEqual(self.url_open('/sat/api/employees').status_code, 403)
        self.authenticate(self.supervisor.login, self.supervisor.login)
        data = self.url_open('/sat/api/employees', params={'query': self.foreign.name}).json()
        self.assertEqual(data['rows'], [])
        response = self.url_open('/sat/api/employees/attendance', data={
            'csrf_token': data['csrf'], 'employee_id': self.foreign.id, 'action': 'arrival',
            'request_key': str(uuid4())})
        self.assertEqual(response.status_code, 404)
        response = self.url_open('/sat/api/employees/attendance', data={
            'employee_id': self.employee.id, 'action': 'arrival', 'request_key': str(uuid4())})
        self.assertEqual(response.status_code, 400)
