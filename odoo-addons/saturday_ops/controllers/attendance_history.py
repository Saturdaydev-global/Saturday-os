from datetime import datetime, timezone, timedelta
from uuid import UUID

from odoo import http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from .employees import ZONE, day_bounds, serialize, require_attendance
from .operations import APP, json_response, parse_positive


def require_corrections():
    require_attendance()
    if not request.env.user.has_group('hr.group_hr_manager'):
        raise Forbidden('HR management access is required.')


def parse_local(value):
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            raise ValueError
        return parsed.replace(tzinfo=ZONE).astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
    except (ValueError, TypeError):
        raise BadRequest('Enter a valid Sri Lanka date and time.') from None


def utc(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


class SaturdayAttendanceHistory(http.Controller):
    @http.route('/sat/employees/attendance-history', type='http', auth='user', methods=['GET'])
    def app(self):
        require_corrections()
        file = APP / 'index.html'
        if not file.is_file():
            raise NotFound('Frontend build missing.')
        return request.make_response(file.read_text(encoding='utf-8'), headers=[
            ('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/sat/api/employees/attendance-history', type='http', auth='user', methods=['GET'])
    def history(self, query='', start=None, end=None, page='1'):
        require_corrections()
        env = request.env
        page = parse_positive(page, 'page', maximum=10000)
        if len(query) > 100:
            raise BadRequest('Employee search is too long.')
        first, lower, _ = day_bounds(start)
        last, _, upper = day_bounds(end or first.isoformat())
        if first > last or last - first > timedelta(days=366):
            raise BadRequest('Select a valid date range of at most 367 days.')
        model = env['hr.attendance'].with_context(active_test=False)
        domain = [('employee_id.company_id', '=', env.company.id),
                  ('employee_id.name', 'ilike', query), ('check_in', '<', upper),
                  '|', ('check_out', '=', False), ('check_out', '>', lower)]
        records = model.search(domain, order='check_in desc,id desc', limit=50, offset=(page - 1) * 50)
        audits = env['sat.attendance.correction'].search([
            ('company_id', '=', env.company.id), ('attendance_id', 'in', records.ids)], limit=501)
        return json_response({
            'rows': [serialize(record) for record in records],
            'count': model.search_count(domain), 'start': first.isoformat(), 'end': last.isoformat(),
            'csrf': request.csrf_token(),
            'audits': [{'id': a.id, 'attendanceId': a.attendance_id.id, 'reason': a.reason,
                        'reference': a.reference, 'actor': a.create_uid.name, 'recorded': utc(a.create_date),
                        'beforeIn': utc(a.before_in), 'beforeOut': utc(a.before_out),
                        'afterIn': utc(a.after_in), 'afterOut': utc(a.after_out)} for a in audits[:500]],
            'auditTruncated': len(audits) > 500,
        })

    @http.route('/sat/api/employees/attendance-history/correct', type='http', auth='user', methods=['POST'])
    def correct(self, attendance_id=None, request_key=None, reason=None, arrival=None, departure=None):
        require_corrections()
        env = request.env
        record = env['hr.attendance'].with_context(active_test=False).search([
            ('id', '=', parse_positive(attendance_id, 'attendance')),
            ('employee_id.company_id', '=', env.company.id)], limit=1)
        if not record:
            raise NotFound('Attendance not found.')
        try:
            ref = str(UUID(request_key))
        except (ValueError, TypeError, AttributeError):
            raise BadRequest('Invalid correction reference.') from None
        try:
            with env.cr.savepoint():
                audit = env['sat.attendance.correction']._correct(
                    record, ref, reason, parse_local(arrival), parse_local(departure) if departure else False)
        except ValidationError as exc:
            return request.make_json_response({'error': str(exc)}, status=400,
                                              headers=[('Cache-Control', 'no-store')])
        except AccessError:
            raise Forbidden('HR management access is required.') from None
        return json_response({'id': audit.id, 'reference': audit.reference, 'attendanceId': record.id})
