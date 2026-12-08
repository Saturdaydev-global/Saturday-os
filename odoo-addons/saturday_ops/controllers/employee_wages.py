from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation

from odoo import http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from .operations import APP, json_response, parse_positive
from ..models.employee_wages import business_today
from ..models.employee_adjustments import payment_matches, target_record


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


def accounting_status(record):
    matches = payment_matches(record)
    if record.voided:
        if not matches:
            return 'voided'
        if not request.env.user.has_group('account.group_account_readonly'):
            return 'voided (linked)'
        try:
            matches._reversal_evidence()
        except (ValidationError, AccessError):
            return 'voided (review)'
        return 'voided (accounting reversed)'
    if not matches:
        return 'unverified'
    if not request.env.user.has_group('account.group_account_readonly'):
        return 'linked'
    try:
        matches._check_payment(record, matches.payment_id)
    except (ValidationError, AccessError):
        return 'review'
    return 'verified'


def advance_row(advance):
    return {'id': advance.id, 'day': str(advance.day), 'reference': advance.reference,
            'amount': advance.amount_cents, 'remaining': advance.remaining_cents,
            'voided': advance.voided, 'accounting': accounting_status(advance)}


def settlement_row(line):
    matches = payment_matches(line)
    return {'id': line.id, 'day': str(line.day), 'wageDay': str(line.wage_id.day),
            'reference': line.reference, 'paid': line.paid_cents, 'deduction': line.deduction_cents,
            'advance': line.advance_id.reference or None, 'voided': line.voided,
            'accounting': accounting_status(line) if line.paid_cents or line.voided else 'not applicable',
            'allocationCount': len(matches._settlements()) if matches else 0,
            'paymentNumber': matches.payment_id.name if matches and request.env.user.has_group('account.group_account_readonly') else None}


def report_dates(start, end):
    try:
        first = date.fromisoformat(start) if start else None
        last = date.fromisoformat(end) if end else None
        if first and last and first > last:
            raise ValueError
    except (ValueError, TypeError):
        raise BadRequest('Invalid report date range.') from None
    return ([('day', '>=', first)] if first else []) + ([('day', '<=', last)] if last else [])


def factory_salary_report(env, query, page, dates):
    employees = env['hr.employee'].with_context(active_test=False)
    domain = [('company_id', '=', env.company.id), ('name', 'ilike', query)]
    selected = employees.search(domain, order='name,id', limit=50, offset=(page - 1) * 50)
    wage_fields = ['gross_cents:sum', 'paid_cents:sum', 'deducted_cents:sum', 'outstanding_cents:sum']
    advance_fields = ['remaining_cents:sum']
    common = [('company_id', '=', env.company.id)]
    matched = common + [('employee_id.name', 'ilike', query)]
    selected_domain = common + [('employee_id', 'in', selected.ids)]
    wages = env['sat.employee.wage'].with_context(active_test=False)
    advances = env['sat.employee.advance'].with_context(active_test=False)
    wage_rows = {employee.id: values for employee, *values in wages._read_group(
        selected_domain + dates, groupby=['employee_id'], aggregates=wage_fields)}
    advance_rows = {employee.id: remaining or 0 for employee, remaining in advances._read_group(
        selected_domain, groupby=['employee_id'], aggregates=advance_fields)}

    def amounts(values, remaining):
        gross, paid, deducted, outstanding = [value or 0 for value in values]
        return {'gross': gross, 'paid': paid, 'deducted': deducted,
                'outstanding': outstanding, 'advanceRemaining': remaining or 0}

    totals = wages._read_group(matched + dates, aggregates=wage_fields)
    advance_totals = advances._read_group(matched, aggregates=advance_fields)
    return {
        'count': employees.search_count(domain), 'pageSize': 50,
        'rows': [{'id': employee.id, 'name': employee.name, 'active': employee.active,
                  **amounts(wage_rows.get(employee.id, [0, 0, 0, 0]), advance_rows.get(employee.id, 0))}
                 for employee in selected],
        'totals': amounts(totals[0] if totals else [0, 0, 0, 0],
                          advance_totals[0][0] if advance_totals else 0),
    }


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
    def report(self, employee_id=None, query='', page='1', start=None, end=None):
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
                    'advanceCount': 0, 'settlementCount': 0, 'openWages': [], 'openAdvances': [],
                    'corrections': [], 'correctionCount': 0, 'unmatchedAdvances': 0, 'unmatchedPayments': 0,
                    'canVerify': env.user.has_group('account.group_account_readonly')}
        page = parse_positive(page, 'page', maximum=10000)
        dates = report_dates(start, end)
        if not employee_id:
            response['summary'] = factory_salary_report(env, query, page, dates)
            return json_response(response)
        employee = env['hr.employee'].with_context(active_test=False).search(
            domain + [('id', '=', parse_positive(employee_id, 'employee'))], limit=1)
        if not employee:
            raise NotFound('Employee not found.')
        domain += [('employee_id', '=', employee.id)]
        all_dates = list(domain)
        domain += dates
        wages = env['sat.employee.wage']
        advances = env['sat.employee.advance']
        settlements = env['sat.employee.settlement']
        offset = (page - 1) * 50
        totals = wages._read_group(domain, aggregates=['outstanding_cents:sum'])
        corrections = env['sat.employee.correction']
        audit_domain = list(all_dates)
        def utc_start(local_day):
            return datetime.combine(local_day, time.min, ZoneInfo('Asia/Colombo')).astimezone(timezone.utc).replace(tzinfo=None)

        if start:
            audit_domain.append(('create_date', '>=', utc_start(date.fromisoformat(start))))
        if end:
            audit_domain.append(('create_date', '<', utc_start(date.fromisoformat(end) + timedelta(days=1))))
        response.update({
            'wages': [wage_row(w) for w in wages.search(domain, limit=50, offset=offset)],
            'advances': [advance_row(a) for a in advances.search(domain, limit=50, offset=offset)],
            'settlements': [settlement_row(s) for s in settlements.search(domain, limit=50, offset=offset)],
            'openWages': [wage_row(w) for w in wages.search(all_dates + [('outstanding_cents', '>', 0)], limit=100)],
            'openAdvances': [advance_row(a) for a in advances.search(all_dates + [('remaining_cents', '>', 0)], limit=100)],
            'outstanding': (totals[0][0] or 0) if totals else 0,
            'count': wages.search_count(domain), 'advanceCount': advances.search_count(domain),
            'settlementCount': settlements.search_count(domain),
            'unmatchedAdvances': advances.search_count(domain + [('voided', '=', False), ('payment_match_ids', '=', False)]),
            'unmatchedPayments': settlements.search_count(domain + [('voided', '=', False), ('paid_cents', '>', 0), ('payment_match_ids', '=', False), ('additional_payment_match_ids', '=', False)]),
            'correctionCount': corrections.search_count(audit_domain),
            'corrections': [{'id': c.id, 'kind': c.kind, 'reference': c.reference, 'reason': c.reason,
                             'before': c.before, 'after': c.after, 'date': c.create_date.replace(tzinfo=timezone.utc).isoformat(),
                             'target': c[c.kind + '_id'].id} for c in corrections.search(audit_domain, limit=50, offset=offset)],
        })
        return json_response(response)

    @http.route('/sat/api/employees/wages/correct', type='http', auth='user', methods=['POST'])
    def correct(self, employee_id=None, kind=None, record_id=None, reference=None, reason=None,
                base=None, overtime=None, overtime_hours=None):
        require_salary()
        env = request.env
        try:
            with env.cr.savepoint():
                target = target_record(env, kind, parse_positive(record_id, 'record'))
                if target.employee_id.id != parse_positive(employee_id, 'employee'):
                    raise ValidationError('Select a record for this employee.')
                values = None
                if kind == 'wage':
                    if base is None or base == '':
                        raise ValidationError('Enter the corrected approved wage.')
                    try:
                        hours = float(overtime_hours or '0')
                    except ValueError:
                        raise ValidationError('Enter valid overtime hours.') from None
                    values = {'base_cents': amount(base), 'overtime_cents': amount(overtime),
                              'overtime_hours': hours}
                result = env['sat.employee.correction']._correct(kind, target.id, reference, reason, values)
        except ValidationError as exc:
            return request.make_json_response({'error': str(exc)}, status=400, headers=[('Cache-Control', 'no-store')])
        except AccessError:
            raise Forbidden('Salary access is required.') from None
        return json_response({'id': result.id})

    @http.route('/sat/api/employees/wages/verify', type='http', auth='user', methods=['POST'])
    def verify(self, employee_id=None, kind=None, record_id=None, payment_id=None, payment_number=None, additional_ids=None):
        require_salary()
        env = request.env
        if not env.user.has_group('account.group_account_readonly'):
            raise Forbidden('Salary and accounting access are required.')
        try:
            with env.cr.savepoint():
                target = target_record(env, kind, parse_positive(record_id, 'record'))
                if target.employee_id.id != parse_positive(employee_id, 'employee'):
                    raise ValidationError('Select a record for this employee.')
                if payment_id:
                    native_id = parse_positive(payment_id, 'native payment')
                else:
                    if not payment_number or len(payment_number.strip()) > 100:
                        raise ValidationError('Enter the native payment number.')
                    payments = env['account.payment'].search([
                        ('company_id', '=', env.company.id), ('name', '=', payment_number.strip()),
                    ], limit=2)
                    if len(payments) != 1:
                        raise ValidationError('Enter an exact, unique native payment number.')
                    native_id = payments.id
                if additional_ids and len(additional_ids) > 600:
                    raise ValidationError('Too many additional allocations.')
                extra_ids = [parse_positive(value, 'settlement') for value in additional_ids.split(',')] if additional_ids else []
                result = env['sat.employee.payment.match']._match(kind, target.id, native_id, extra_ids)
        except ValidationError as exc:
            return request.make_json_response({'error': str(exc)}, status=400, headers=[('Cache-Control', 'no-store')])
        except AccessError:
            raise Forbidden('Salary and accounting access are required.') from None
        return json_response({'id': result.id})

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
            if selected_day.isoformat() != day or selected_day > business_today():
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
                    if existing and existing.voided:
                        raise ValidationError('This advance reference was voided. Use a new reference for a new entry.')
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
                    if wage_id and wage_day and str(env['sat.employee.wage'].browse(wage).day) != wage_day:
                        raise ValidationError('Selected wage and entered date differ.')
                    advance_record = parse_positive(advance_id, 'advance') if advance_id else False
                    if not advance_record and advance_reference:
                        advance_record = env['sat.employee.advance'].search(company + [
                            ('employee_id', '=', employee), ('reference', '=', advance_reference.strip().upper()),
                        ], limit=1).id
                        if not advance_record:
                            raise ValidationError('Advance reference not found for this employee.')
                    if advance_id and advance_reference and not env['sat.employee.advance'].search(company + [
                            ('id', '=', advance_record), ('employee_id', '=', employee),
                            ('reference', '=', advance_reference.strip().upper())], limit=1):
                        raise ValidationError('Selected advance and entered reference differ.')
                    ref = (reference or '').strip().upper()
                    vals = {'wage_id': wage, 'day': day, 'reference': ref, 'paid_cents': amount(payment),
                            'advance_id': advance_record, 'deduction_cents': amount(deduction)}
                    existing = model.search(company + [('reference', '=', ref)], limit=1)
                    if existing and (existing.wage_id.id, str(existing.day), existing.paid_cents,
                                     existing.advance_id.id or False, existing.deduction_cents) != (
                            wage, day, vals['paid_cents'], advance_record, vals['deduction_cents']):
                        raise ValidationError('Settlement reference already used for different details.')
                    if existing and existing.voided:
                        raise ValidationError('This settlement reference was voided. Use a new reference for a new entry.')
                    record = existing or model.create(vals)
                else:
                    raise BadRequest('Select a record type.')
        except ValidationError as exc:
            return request.make_json_response({'error': str(exc)}, status=400,
                                              headers=[('Cache-Control', 'no-store')])
        except AccessError:
            raise Forbidden('Salary access is required.') from None
        return json_response({'id': record.id})
