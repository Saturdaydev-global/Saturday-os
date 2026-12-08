from uuid import uuid4

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestAttendanceCorrection(HttpCase):
    def test_audit_and_company_role_isolation(self):
        env = self.env
        company = env.company
        manager = new_test_user(env, login='attendance_correction_manager',
                                groups='base.group_user,hr.group_hr_manager,hr_attendance.group_hr_attendance_user',
                                company_id=company.id)
        supervisor = new_test_user(env, login='attendance_correction_supervisor',
                                   groups='base.group_user,hr_attendance.group_hr_attendance_user',
                                   company_id=company.id)
        employee = env['hr.employee'].create({'name': 'Correction test worker', 'company_id': company.id})
        attendance = env['hr.attendance'].create({
            'employee_id': employee.id, 'check_in': '2024-02-01 02:30:00', 'check_out': '2024-02-01 10:30:00'})
        other = env['hr.attendance'].create({
            'employee_id': employee.id, 'check_in': '2024-02-01 12:00:00', 'check_out': '2024-02-01 13:00:00'})
        foreign_company = env['res.company'].create({'name': 'Correction foreign company'})
        foreign_employee = env['hr.employee'].with_company(foreign_company).create({
            'name': 'Correction foreign worker', 'company_id': foreign_company.id})
        foreign = env['hr.attendance'].with_company(foreign_company).create({
            'employee_id': foreign_employee.id, 'check_in': '2024-02-01 02:30:00', 'check_out': '2024-02-01 10:30:00'})
        url = '/sat/api/employees/attendance-history'
        self.authenticate(supervisor.login, supervisor.login)
        self.assertEqual(self.url_open(url).status_code, 403)
        self.authenticate(manager.login, manager.login)
        params = {'query': 'Correction test worker', 'start': '2024-02-01', 'end': '2024-02-01'}
        report = self.url_open(url, params=params).json()
        self.assertEqual(report['count'], 2)
        body = {'csrf_token': report['csrf'], 'attendance_id': attendance.id, 'request_key': str(uuid4()),
                'arrival': '2024-02-01T08:15:00', 'departure': '2024-02-01T16:00:00', 'reason': 'Approved correction'}
        self.assertEqual(self.url_open(url + '/correct', data={**body, 'attendance_id': foreign.id}).status_code, 404)
        self.assertEqual(self.url_open(url + '/correct', data={**body, 'departure': '2024-02-01T07:00:00'}).status_code, 400)
        self.assertEqual(self.url_open(url + '/correct', data={**body, 'departure': '2024-02-01T18:00:00'}).status_code, 400)
        result = self.url_open(url + '/correct', data=body)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(self.url_open(url + '/correct', data=body).json(), result.json())
        self.assertEqual(self.url_open(url + '/correct', data={**body, 'reason': 'Different'}).status_code, 400)
        history = self.url_open(url, params=params).json()
        self.assertEqual(len(history['audits']), 1)
        audit = history['audits'][0]
        self.assertEqual(audit['beforeIn'], '2024-02-01T02:30:00+00:00')
        self.assertEqual(audit['afterIn'], '2024-02-01T02:45:00+00:00')
        self.assertEqual(audit['reason'], 'Approved correction')
        self.assertEqual(str(attendance.check_in), '2024-02-01 02:45:00')
        self.assertEqual(str(other.check_in), '2024-02-01 12:00:00')
        evidence = env['sat.attendance.correction'].with_user(manager).browse(result.json()['id'])
        with self.assertRaises(AccessError):
            evidence.write({'reason': 'Rewrite history'})
        with self.assertRaises(AccessError):
            evidence.unlink()
        native = attendance.with_user(manager)
        with self.assertRaises(ValidationError), env.cr.savepoint():
            native.write({'check_in': '2024-02-01 02:00:00'})
        with self.assertRaises(ValidationError), env.cr.savepoint():
            native.with_context(_sat_native_automation=True).write({'check_out': '2024-02-01 11:00:00'})
        with self.assertRaises(ValidationError), env.cr.savepoint():
            native.unlink()
        with self.assertRaises(ValidationError), env.cr.savepoint():
            employee.unlink()
        self.assertEqual(str(attendance.check_in), '2024-02-01 02:45:00')
        employee.active = False
        self.assertEqual(self.url_open(url, params=params).json()['count'], 2)
