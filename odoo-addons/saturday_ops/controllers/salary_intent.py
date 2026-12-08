from hashlib import sha256
import json
from uuid import UUID

from odoo import http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from .operations import json_response, parse_positive
from .employee_wages import SaturdayWages, require_salary


FIELDS = {
    'record': {'kind', 'employee_id', 'day', 'reference', 'base', 'overtime_hours', 'overtime',
               'payment', 'deduction', 'wage_id', 'advance_id', 'advance', 'wage_day', 'advance_reference'},
    'correct': {'employee_id', 'kind', 'record_id', 'reference', 'reason', 'base', 'overtime', 'overtime_hours'},
    'verify': {'employee_id', 'kind', 'record_id', 'payment_id', 'payment_number', 'additional_ids'},
}


def scope():
    env = request.env
    return sha256(f'{env.cr.dbname}:{env.uid}:{env.company.id}'.encode()).hexdigest()


def require_scope(value):
    require_salary()
    if value != scope():
        raise Forbidden('Salary request belongs to a different account.')


def serialize(intent):
    if not intent:
        return None
    return {'key': intent.key, 'action': intent.action, 'state': intent.state,
            'employee': intent.employee_id.name, 'receiptId': intent.receipt_id or None,
            'error': intent.error or None, 'payload': intent.payload if intent.state == 'pending' else None}


def key_value(value):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise BadRequest('Invalid salary request reference.') from None


class SaturdaySalaryIntent(http.Controller):
    @http.route('/sat/api/employees/wages/intent', type='http', auth='user', methods=['GET'])
    def status(self, key=None):
        require_salary()
        model = request.env['sat.salary.intent']
        domain = model._own_domain()
        if key:
            intent = model.search(domain + [('key', '=', key_value(key))], limit=1)
        else:
            intent = model.search(domain + [('state', '=', 'pending')], limit=1) or model.search(domain, limit=1)
        return json_response({'scope': scope(), 'csrf': request.csrf_token(), 'intent': serialize(intent)})

    @http.route('/sat/api/employees/wages/intent/stage', type='http', auth='user', methods=['POST'])
    def stage(self, request_key=None, action=None, account_scope=None, **payload):
        require_scope(account_scope)
        if action not in FIELDS or set(payload) - FIELDS[action]:
            raise BadRequest('Invalid salary request fields.')
        if any(not isinstance(v, str) or len(v) > 600 for v in payload.values()):
            raise BadRequest('Salary request is too large.')
        parse_positive(payload.get('employee_id'), 'employee')
        if payload.get('kind') not in ('wage', 'advance', 'settlement'):
            raise BadRequest('Select a salary record type.')
        if action == 'verify' and not request.env.user.has_group('account.group_account_readonly'):
            raise Forbidden('Salary and accounting access are required.')
        try:
            with request.env.cr.savepoint():
                intent = request.env['sat.salary.intent']._stage(key_value(request_key), action, payload)
        except ValidationError as exc:
            return request.make_json_response({'error': str(exc)}, status=409, headers=[('Cache-Control', 'no-store')])
        return json_response({'scope': scope(), 'intent': serialize(intent)})

    @http.route('/sat/api/employees/wages/intent/commit', type='http', auth='user', methods=['POST'])
    def commit(self, request_key=None, account_scope=None):
        require_scope(account_scope)
        env = request.env
        model = env['sat.salary.intent']
        intent = model.search(model._own_domain() + [('key', '=', key_value(request_key))], limit=1)
        if not intent:
            raise NotFound('Salary request not found.')
        if not intent.try_lock_for_update():
            raise Conflict('Salary request is being processed. Retry the same request.')
        if intent.state != 'pending':
            return json_response({'scope': scope(), 'intent': serialize(intent)})
        action = intent.action
        if action == 'verify' and not env.user.has_group('account.group_account_readonly'):
            raise Forbidden('Salary and accounting access are required.')
        # Existing controller operations retain their native validation and transaction
        # savepoints. An unknown exception rolls back the receipt and any write together.
        try:
            with env.cr.savepoint():
                response = getattr(SaturdayWages(), action)(**intent.payload)
        except BadRequest as exc:
            intent._finish('rejected', error=exc.description[:500])
            return json_response({'scope': scope(), 'intent': serialize(intent)})
        data = json.loads(response.get_data(as_text=True))
        if response.status_code == 200 and type(data.get('id')) is int and data['id'] > 0:
            intent._finish('done', receipt_id=data['id'])
        elif response.status_code == 400 and isinstance(data.get('error'), str):
            intent._finish('rejected', error=data['error'][:500])
        else:
            raise Conflict('Salary result not confirmed. Retry the same request.')
        return json_response({'scope': scope(), 'intent': serialize(intent)})

    @http.route('/sat/api/employees/wages/intent/discard', type='http', auth='user', methods=['POST'])
    def discard(self, request_key=None, account_scope=None):
        require_scope(account_scope)
        model = request.env['sat.salary.intent']
        intent = model.search(model._own_domain() + [('key', '=', key_value(request_key))], limit=1)
        if not intent:
            raise NotFound('Salary request not found.')
        if not intent.try_lock_for_update():
            raise Conflict('Salary request is being processed. Refresh before discarding.')
        if intent.state == 'pending':
            intent._finish('rejected', error='Unsubmitted request discarded by operator.')
        return json_response({'scope': scope(), 'intent': serialize(intent)})
