from uuid import UUID

from odoo import http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from .operations import APP, json_response, parse_positive


def require_directory():
    if not request.env.user.has_group('hr.group_hr_manager'):
        raise Forbidden('Employee management access is required.')


def row(employee):
    return {'id': employee.id, 'name': employee.name, 'active': employee.active,
            'revision': employee.write_date.isoformat() if employee.write_date else ''}


class SaturdayEmployeeDirectory(http.Controller):
    @http.route('/sat/employees/directory', type='http', auth='user', methods=['GET'])
    def app(self):
        require_directory()
        file = APP / 'index.html'
        if not file.is_file():
            raise NotFound('Frontend build missing.')
        return request.make_response(file.read_text(encoding='utf-8'), headers=[
            ('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/sat/api/employees/directory', type='http', auth='user', methods=['GET'])
    def directory(self, query='', status='active', page='1'):
        require_directory()
        env = request.env
        page = parse_positive(page, 'page', maximum=10000)
        if len(query) > 100 or status not in ('active', 'inactive', 'all'):
            raise BadRequest('Invalid employee filter.')
        model = env['hr.employee'].with_context(active_test=False)
        domain = [('company_id', '=', env.company.id), ('name', 'ilike', query)]
        if status != 'all':
            domain.append(('active', '=', status == 'active'))
        employees = model.search(domain, order='name,id', limit=50, offset=(page - 1) * 50)
        return json_response({'rows': [row(e) for e in employees],
                              'count': model.search_count(domain), 'csrf': request.csrf_token()})

    @http.route('/sat/api/employees/directory/save', type='http', auth='user', methods=['POST'])
    def save(self, name=None, employee_id=None, active='true', revision=None, request_key=None):
        require_directory()
        env = request.env
        name = (name or '').strip()
        if not name or len(name) > 120 or active not in ('true', 'false'):
            raise BadRequest('Enter a name and valid status.')
        model = env['hr.employee'].with_context(active_test=False)
        domain = [('company_id', '=', env.company.id)]
        try:
            with env.cr.savepoint():
                if employee_id:
                    employee = model.search(domain + [('id', '=', parse_positive(employee_id, 'employee'))], limit=1)
                    if not employee:
                        raise NotFound('Employee not found.')
                    if not employee.try_lock_for_update():
                        raise Conflict('Employee is being updated. Refresh and retry.')
                    current = row(employee)
                    if current['name'] == name and current['active'] == (active == 'true'):
                        return json_response(current)
                    if current['revision'] != revision:
                        raise Conflict('Employee changed. Refresh before editing.')
                    if active == 'false' and env['hr.attendance'].search_count([
                            ('employee_id', '=', employee.id), ('check_out', '=', False)]):
                        raise Conflict('Record departure before making this employee inactive.')
                    employee.write({'name': name, 'active': active == 'true'})
                else:
                    if active != 'true':
                        raise BadRequest('Create the employee as active first.')
                    try:
                        key = str(UUID(request_key))
                    except (ValueError, TypeError, AttributeError):
                        raise BadRequest('Invalid employee creation reference.') from None
                    employee = model.search(domain + [('sat_directory_key', '=', key)], limit=1)
                    if employee:
                        if employee.name != name:
                            raise Conflict('Creation reference already used. Search for the existing employee.')
                    else:
                        employee = model.create({'name': name, 'company_id': env.company.id,
                                                 'sat_directory_key': key})
        except AccessError:
            raise Forbidden('Employee management access is required.') from None
        except ValidationError as exc:
            return request.make_json_response({'error': str(exc)}, status=400,
                                              headers=[('Cache-Control', 'no-store')])
        return json_response(row(employee))
