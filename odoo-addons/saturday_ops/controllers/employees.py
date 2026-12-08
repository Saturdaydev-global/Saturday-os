from hashlib import sha256
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from .operations import APP, json_response, parse_positive


ZONE = ZoneInfo('Asia/Colombo')


def require_attendance():
    if not request.env.user.has_group('hr_attendance.group_hr_attendance_user'):
        raise Forbidden('Attendance access is required.')


def attendance_scope():
    env = request.env
    return sha256(f'{env.cr.dbname}:{env.uid}:{env.company.id}'.encode()).hexdigest()


def employee_domain():
    return [('company_id', '=', request.env.company.id)]


def serialize(attendance):
    def timestamp(value):
        return value.replace(tzinfo=timezone.utc).isoformat() if value else None
    return {
        'id': attendance.id,
        'employeeId': attendance.employee_id.id,
        'name': attendance.employee_id.name,
        'arrival': timestamp(attendance.check_in),
        'departure': timestamp(attendance.check_out),
        'hours': attendance.worked_hours,
    }


def day_bounds(value):
    try:
        day = date.fromisoformat(value) if value else datetime.now(ZONE).date()
    except (ValueError, TypeError):
        raise BadRequest('Invalid date.')
    start = datetime.combine(day, time.min, ZONE).astimezone(timezone.utc).replace(tzinfo=None)
    return day, start, start + timedelta(days=1)


class SaturdayEmployees(http.Controller):
    @http.route('/sat/employees', type='http', auth='user', methods=['GET'])
    def app(self):
        require_attendance()
        file = APP / 'index.html'
        if not file.is_file():
            raise NotFound('Frontend build missing.')
        return request.make_response(file.read_text(encoding='utf-8'), headers=[
            ('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/sat/api/employees', type='http', auth='user', methods=['GET'])
    def employees(self, query='', page='1', day=None):
        require_attendance()
        env = request.env
        page = parse_positive(page, 'page', maximum=10000)
        if len(query) > 100:
            raise BadRequest('Search is too long.')
        selected_day, start, end = day_bounds(day)
        domain = employee_domain() + [('name', 'ilike', query)]
        employees = env['hr.employee'].search(domain, order='name,id', limit=50,
                                               offset=(page - 1) * 50)
        attendances = env['hr.attendance']
        opens = attendances.search([('employee_id', 'in', employees.ids), ('check_out', '=', False)])
        open_by_employee = {a.employee_id.id: a.id for a in opens}
        history = attendances.search([
            ('employee_id', 'in', employees.ids), ('check_in', '<', end),
            '|', ('check_out', '=', False), ('check_out', '>', start),
        ], order='check_in desc,id desc', limit=501)
        return json_response({
            'rows': [{'id': e.id, 'name': e.name, 'openId': open_by_employee.get(e.id)} for e in employees],
            'count': env['hr.employee'].search_count(domain),
            'day': selected_day.isoformat(),
            'history': [serialize(a) for a in history[:500]],
            'historyTruncated': len(history) > 500,
            'csrf': request.csrf_token(),
            'scope': attendance_scope(),
            'canManageEmployees': env.user.has_group('hr.group_hr_user'),
            'canRecordWages': env.user.has_group('hr.group_hr_manager'),
        })

    @http.route('/sat/api/employees/attendance', type='http', auth='user', methods=['POST'])
    def mark_attendance(self, employee_id=None, action=None, request_key=None, attendance_id=None, scope=None):
        require_attendance()
        env = request.env
        if scope is not None and scope != attendance_scope():
            raise Forbidden('Attendance request belongs to a different account.')
        employee = env['hr.employee'].with_context(active_test=False).search(employee_domain() + [
            ('id', '=', parse_positive(employee_id, 'employee'))], limit=1)
        if not employee:
            raise NotFound('Employee not found.')
        try:
            key = str(UUID(request_key))
        except (ValueError, TypeError, AttributeError):
            raise BadRequest('Invalid request key.')
        attendances = env['hr.attendance']
        domain = [('employee_id', '=', employee.id)]
        def receipt(attendance):
            return json_response({**serialize(attendance), 'scope': attendance_scope(), 'requestKey': key})

        def rejected_arrival(reason):
            return request.make_json_response({
                'scope': attendance_scope(), 'requestKey': key,
                'employeeId': employee.id, 'rejected': True, 'error': reason,
            }, status=409, headers=[('Cache-Control', 'no-store')])

        try:
            if action == 'arrival':
                existing = attendances.search(domain + [('sat_check_in_key', '=', key)], limit=1)
                if existing:
                    return receipt(existing)
                if not employee.active:
                    return rejected_arrival('Employee is inactive.')
                if attendances.search_count(domain + [('check_out', '=', False)]):
                    return rejected_arrival('Another arrival is already recorded. Refresh attendance.')
                attendance = attendances.create({
                    'employee_id': employee.id, 'check_in': fields.Datetime.now(),
                    'sat_check_in_key': key,
                })
            elif action == 'departure':
                attendance = attendances.search(domain + [
                    ('id', '=', parse_positive(attendance_id, 'attendance'))], limit=1)
                if not attendance:
                    raise NotFound('Attendance not found.')
                if not attendance.check_out:
                    # Native write serializes on the employee before attendance
                    # and overtime rows; avoid an inverted lock order here.
                    attendance.write({'check_out': fields.Datetime.now()})
            else:
                raise BadRequest('Select arrival or departure.')
        except AccessError:
            raise Forbidden('Attendance access is required.')
        return receipt(attendance)
