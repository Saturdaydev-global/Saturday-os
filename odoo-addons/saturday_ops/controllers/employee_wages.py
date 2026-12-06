from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from odoo import http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from .operations import APP, json_response, parse_positive


def require_salary():
    if not request.env.user.has_group('hr.group_hr_manager'):
        raise Forbidden('Salary access is required.')


def amount(value):
    try:
        number = Decimal(value or '0')
        if not number.is_finite() or not 0 <= number <= 10_000_000:
            raise ValueError
        scaled = number * 100
        if scaled != scaled.to_integral_value():
            raise ValueError
        return int(scaled)
    except (InvalidOperation, ValueError, TypeError):
        raise BadRequest('Enter a valid LKR amount.') from None


def wage_row(wage):
    return {
        'id': wage.id, 'day': str(wage.day), 'base': wage.base_cents,
        'overtimeHours': wage.overtime_hours, 'overtime': wage.overtime_cents,
        'gross': wage.gross_cents, 'paid': wage.paid_cents,
        'deducted': wage.deducted_cents, 'outstanding': wage.outstanding_cents,
    }


def advance_row(advance):
    return {'id': advance.id, 'day': str(advance.day), 'reference': advance.reference,
            'amount': advance.amount_cents, 'remaining': advance.remaining_cents}


def settlement_row(line):
    return {'id': line.id, 'day': str(line.day), 'wageDay': str(line.wage_id.day),
            'reference': line.reference, 'paid': line.paid_cents, 'deduction': line.deduction_cents,
            'advance': line.advance_id.reference or None}


class SaturdayWages(http.Controller):
    @http.route('/sat/employees/wages', type='http', auth='user', methods=['GET'])
    def app(self):
        require_salary()
        file = APP / 'index.html'
        if not file.is_file():
            raise NotFound('Frontend build missing.')
        return request.make_response(file.read_text(encoding='utf-8'), headers=[
            ('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/sat/api/employees/wages', type='http', auth='user', methods=['GET'])
    def report(self, employee_id=None, query='', page='1'):
        require_salary()
        env = request.env
        if len(query) > 100:
            raise BadRequest('Search is too long.')
        domain = [('company_id', '=', env.company.id)]
        employee_domain = domain + [('name', 'ilike', query)]
        employees = env['hr.employee'].with_context(active_test=False).search(
            employee_domain, order='name,id', limit=51)
        response = {'employees': [{'id': e.id, 'name': e.name} for e in employees[:50]],
                    'employeesTruncated': len(employees) > 50, 'csrf': request.csrf_token(),
                    'wages': [], 'advances': [], 'settlements': [], 'outstanding': 0, 'count': 0,
                    'advanceCount': 0, 'settlementCount': 0, 'openWages': [], 'openAdvances': []}
        if not employee_id:
            return json_response(response)
        employee = env['hr.employee'].with_context(active_test=False).search(
            domain + [('id', '=', parse_positive(employee_id, 'employee'))], limit=1)
        if not employee:
            raise NotFound('Employee not found.')
        domain += [('employee_id', '=', employee.id)]
        page = parse_positive(page, 'page', maximum=10000)
        wages = env['sat.employee.wage']
        advances = env['sat.employee.advance']
        settlements = env['sat.employee.settlement']
        offset = (page - 1) * 50
        totals = wages._read_group(domain, aggregates=['outstanding_cents:sum'])
        response.update({
            'wages': [wage_row(w) for w in wages.search(domain, limit=50, offset=offset)],
            'advances': [advance_row(a) for a in advances.search(domain, limit=50, offset=offset)],
            'settlements': [settlement_row(s) for s in settlements.search(domain, limit=50, offset=offset)],
            'openWages': [wage_row(w) for w in wages.search(domain + [('outstanding_cents', '>', 0)], limit=100)],
            'openAdvances': [advance_row(a) for a in advances.search(domain + [('remaining_cents', '>', 0)], limit=100)],
            'outstanding': (totals[0][0] or 0) if totals else 0,
            'count': wages.search_count(domain), 'advanceCount': advances.search_count(domain),
            'settlementCount': settlements.search_count(domain),
        })
        return json_response(response)

    @http.route('/sat/api/employees/wages/record', type='http', auth='user', methods=['POST'])
    def record(self, kind=None, employee_id=None, day=None, reference=None, base=None,
               overtime_hours=None, overtime=None, payment=None, deduction=None,
               wage_id=None, advance_id=None, advance=None, wage_day=None, advance_reference=None):
        require_salary()
        env = request.env
        employee = parse_positive(employee_id, 'employee')
        company = [('company_id', '=', env.company.id)]
        try:
            selected_day = date.fromisoformat(day or '')
            if selected_day.isoformat() != day or selected_day > datetime.now(ZoneInfo('Asia/Colombo')).date():
                raise ValueError
        except (ValueError, TypeError):
            raise BadRequest('Enter a valid date no later than today.') from None
        try:
            # Roll back the entire allocation, including parent revisions, before returning an error.
            with env.cr.savepoint():
                if kind == 'wage':
                    if base is None or base == '':
                        raise BadRequest('Enter the approved daily wage.')
                    try:
                        hours = float(overtime_hours or '0')
                    except ValueError:
                        raise BadRequest('Invalid overtime hours.') from None
                    model = env['sat.employee.wage']
                    vals = {'employee_id': employee, 'day': day, 'base_cents': amount(base),
                            'overtime_hours': hours, 'overtime_cents': amount(overtime)}
                    existing = model.search(company + [('employee_id', '=', employee), ('day', '=', day)], limit=1)
                    if existing and (existing.base_cents, existing.overtime_hours, existing.overtime_cents) != (
                            vals['base_cents'], hours, vals['overtime_cents']):
                        raise ValidationError('A different wage is already recorded for this date.')
                    record = existing or model.create(vals)
                elif kind == 'advance':
                    model = env['sat.employee.advance']
                    ref = (reference or '').strip().upper()
                    vals = {'employee_id': employee, 'day': day, 'reference': ref, 'amount_cents': amount(advance)}
                    existing = model.search(company + [('reference', '=', ref)], limit=1)
                    if existing and (existing.employee_id.id, str(existing.day), existing.amount_cents) != (
                            employee, day, vals['amount_cents']):
                        raise ValidationError('Advance reference already used for different details.')
                    record = existing or model.create(vals)
                elif kind == 'settlement':
                    model = env['sat.employee.settlement']
                    if wage_id:
                        wage_domain = [('id', '=', parse_positive(wage_id, 'wage'))]
                    elif wage_day:
                        try:
                            wage_date = date.fromisoformat(wage_day)
                        except (ValueError, TypeError):
                            raise ValidationError('Enter the recorded wage date.') from None
                        wage_domain = [('day', '=', wage_date)]
                    else:
                        raise ValidationError('Select a wage or enter the recorded wage date.')
                    wage = env['sat.employee.wage'].search(company + wage_domain + [
                        ('employee_id', '=', employee)], limit=1).id
                    if not wage:
                        raise ValidationError('Select a wage for this employee.')
                    advance_record = parse_positive(advance_id, 'advance') if advance_id else False
                    if not advance_record and advance_reference:
                        advance_record = env['sat.employee.advance'].search(company + [
                            ('employee_id', '=', employee), ('reference', '=', advance_reference.strip().upper()),
                        ], limit=1).id
                        if not advance_record:
                            raise ValidationError('Advance reference not found for this employee.')
                    ref = (reference or '').strip().upper()
                    vals = {'wage_id': wage, 'day': day, 'reference': ref, 'paid_cents': amount(payment),
                            'advance_id': advance_record, 'deduction_cents': amount(deduction)}
                    existing = model.search(company + [('reference', '=', ref)], limit=1)
                    if existing and (existing.wage_id.id, str(existing.day), existing.paid_cents,
                                     existing.advance_id.id or False, existing.deduction_cents) != (
                            wage, day, vals['paid_cents'], advance_record, vals['deduction_cents']):
                        raise ValidationError('Settlement reference already used for different details.')
                    record = existing or model.create(vals)
                else:
                    raise BadRequest('Select a record type.')
        except ValidationError as exc:
            return request.make_json_response({'error': str(exc)}, status=400,
                                              headers=[('Cache-Control', 'no-store')])
        except AccessError:
            raise Forbidden('Salary access is required.') from None
        return json_response({'id': record.id})
