from hashlib import sha256
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .employee_wages import require_payroll


class SalaryIntent(models.Model):
    _name = 'sat.salary.intent'
    _description = 'Durable salary request envelope'
    _order = 'id desc'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    user_id = fields.Many2one('res.users', required=True, readonly=True, index=True)
    employee_id = fields.Many2one('hr.employee', required=True, ondelete='restrict', check_company=True)
    key = fields.Char(required=True)
    action = fields.Selection([('record', 'Record'), ('correct', 'Correct'), ('verify', 'Verify')], required=True)
    payload = fields.Json()
    fingerprint = fields.Char(required=True)
    state = fields.Selection([('pending', 'Pending'), ('done', 'Confirmed'), ('rejected', 'Rejected')],
                             required=True, default='pending', index=True)
    receipt_id = fields.Integer()
    error = fields.Char()
    _unique_key = models.Constraint('UNIQUE(company_id, user_id, key)', 'Salary request already exists.')
    _one_pending = models.UniqueIndex(
        '(company_id, user_id) WHERE state = \'pending\'', 'Resolve the pending salary request first.')

    @api.model
    def _own_domain(self):
        require_payroll(self.env)
        return [('company_id', '=', self.env.company.id), ('user_id', '=', self.env.uid)]

    @api.model
    def _stage(self, key, action, payload):
        domain = self._own_domain()
        digest = sha256(json.dumps([action, payload], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        existing = self.search(domain + [('key', '=', key)], limit=1)
        if existing:
            if existing.fingerprint != digest:
                raise ValidationError('Request reference already used for different details.')
            return existing
        if self.search_count(domain + [('state', '=', 'pending')]):
            raise ValidationError('Resolve the pending salary request first.')
        employee = self.env['hr.employee'].with_context(active_test=False).search([
            ('company_id', '=', self.env.company.id), ('id', '=', int(payload['employee_id']))], limit=1)
        if not employee:
            raise ValidationError('Employee not found in the current company.')
        return super().create({
            'company_id': self.env.company.id, 'user_id': self.env.uid, 'employee_id': employee.id,
            'key': key, 'action': action, 'payload': payload, 'fingerprint': digest, 'state': 'pending',
        })

    def _finish(self, state, receipt_id=0, error=None):
        self.ensure_one()
        if self.user_id.id != self.env.uid or self.company_id != self.env.company or self.state != 'pending':
            raise AccessError('Salary request does not belong to the current account.')
        if state not in ('done', 'rejected'):
            raise ValidationError('Invalid request result.')
        # Keep the fingerprint and receipt, not a second copy of salary amounts.
        return super().write({'state': state, 'receipt_id': receipt_id, 'error': error or False, 'payload': False})

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Use the authorized salary request action.')

    def write(self, vals):
        raise AccessError('Salary request evidence cannot be edited.')

    def unlink(self):
        raise AccessError('Salary request evidence cannot be deleted.')
