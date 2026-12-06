from collections import Counter
from math import isfinite

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .employee_wages import cents, day, reference, require_payroll


def target_record(env, kind, record_id):
    if kind not in ('wage', 'advance', 'settlement'):
        raise ValidationError('Select a salary record type.')
    record = env['sat.employee.' + kind].search([
        ('id', '=', record_id), ('company_id', '=', env.company.id),
    ], limit=1)
    if not record:
        raise ValidationError('Salary record not found in the current company.')
    return record


def lock_target(record):
    if record._name == 'sat.employee.settlement':
        record.wage_id._touch()
        if record.advance_id:
            record.advance_id._touch()
    else:
        record._touch()


class EmployeeCorrection(models.Model):
    _name = 'sat.employee.correction'
    _description = 'Salary recording correction audit'
    _order = 'id desc'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    employee_id = fields.Many2one('hr.employee', required=True, readonly=True, check_company=True, ondelete='restrict')
    kind = fields.Selection([('wage', 'Wage'), ('advance', 'Advance'), ('settlement', 'Settlement')], required=True)
    wage_id = fields.Many2one('sat.employee.wage', ondelete='restrict', check_company=True)
    advance_id = fields.Many2one('sat.employee.advance', ondelete='restrict', check_company=True)
    settlement_id = fields.Many2one('sat.employee.settlement', ondelete='restrict', check_company=True)
    reference = fields.Char(required=True)
    reason = fields.Char(required=True)
    native_reversal_id = fields.Many2one('account.move', check_company=True, ondelete='restrict', groups='account.group_account_readonly')
    before = fields.Char(required=True)
    after = fields.Char(required=True)
    _unique_reference = models.Constraint('UNIQUE(company_id, reference)', 'This correction reference already exists.')

    @api.model
    def _correct(self, kind, record_id, ref, reason, values=None):
        require_payroll(self.env)
        record = target_record(self.env, kind, record_id)
        ref = reference(ref)
        if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
            raise ValidationError('Enter a correction reason (up to 500 characters).')
        reason = reason.strip()
        after = 'Voided'
        if kind == 'wage':
            values = values or {}
            base = cents(values.get('base_cents'))
            overtime = cents(values.get('overtime_cents'))
            hours = values.get('overtime_hours')
            if type(hours) not in (float, int) or not isfinite(hours) or not 0 <= hours <= 24 or (not hours and overtime):
                raise ValidationError('Enter valid approved overtime hours and amount.')
            after = f'{base}/{hours:g}/{overtime}'
        existing = self.search([('company_id', '=', self.env.company.id), ('reference', '=', ref)], limit=1)
        if existing:
            if existing.kind != kind or existing[kind + '_id'] != record or existing.reason != reason or existing.after != after:
                raise ValidationError('Correction reference already used for different details.')
            return existing
        lock_target(record)
        native_reversal = False
        if kind == 'wage':
            if base + overtime < record.paid_cents + record.deducted_cents:
                raise ValidationError('Corrected wage cannot be below recorded payments and deductions.')
            before = f'{record.base_cents}/{record.overtime_hours:g}/{record.overtime_cents}'
            record._apply_correction({'base_cents': base, 'overtime_hours': hours, 'overtime_cents': overtime})
        else:
            if record.voided:
                raise ValidationError('This record is already voided.')
            if record.payment_match_ids:
                native_reversal = record.payment_match_ids._reversal_evidence().id
            if kind == 'advance' and record.settlement_ids.filtered(lambda line: not line.voided):
                raise ValidationError('Void the related deductions before correcting this advance.')
            before = (str(record.amount_cents) if kind == 'advance'
                      else f'{record.paid_cents}/{record.deduction_cents}')
            record._void()
        audit = {
            'company_id': self.env.company.id, 'employee_id': record.employee_id.id,
            'kind': kind, kind + '_id': record.id, 'reference': ref,
            'reason': reason, 'before': before, 'after': after,
        }
        if native_reversal:
            audit['native_reversal_id'] = native_reversal
        return super().create(audit)

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Use the authorized salary correction action.')

    def write(self, vals):
        raise AccessError('Correction history cannot be edited.')

    def unlink(self):
        raise AccessError('Correction history cannot be deleted.')


class EmployeePaymentMatch(models.Model):
    _name = 'sat.employee.payment.match'
    _description = 'Native payment verification evidence'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    employee_id = fields.Many2one('hr.employee', required=True, readonly=True, check_company=True, ondelete='restrict')
    advance_id = fields.Many2one('sat.employee.advance', check_company=True, ondelete='restrict')
    settlement_id = fields.Many2one('sat.employee.settlement', check_company=True, ondelete='restrict')
    payment_id = fields.Many2one('account.payment', required=True, check_company=True, ondelete='restrict', groups='account.group_account_readonly')
    move_id = fields.Many2one('account.move', required=True, check_company=True, ondelete='restrict', groups='account.group_account_readonly')
    _unique_payment = models.Constraint('UNIQUE(payment_id)', 'This native payment is already matched.')
    _unique_advance = models.Constraint('UNIQUE(advance_id)', 'This advance is already matched.')
    _unique_settlement = models.Constraint('UNIQUE(settlement_id)', 'This settlement is already matched.')
    _one_target = models.Constraint('CHECK ((advance_id IS NOT NULL) <> (settlement_id IS NOT NULL))', 'Select exactly one salary record.')

    @api.model
    def _check_payment(self, record, payment):
        expected = record.amount_cents if record._name == 'sat.employee.advance' else record.paid_cents
        if (not expected or record.voided or not record.employee_id.work_contact_id
                or payment.company_id != record.company_id or payment.currency_id.name != 'LKR'
                or payment.payment_type != 'outbound' or payment.partner_id != record.employee_id.work_contact_id
                or payment.date != record.day or payment.state != 'paid'
                or not payment.move_id or payment.move_id.state != 'posted'
                or (self and self.move_id != payment.move_id)
                or payment.currency_id.compare_amounts(payment.amount, expected / 100) != 0
                or self.env['account.move'].search_count([
                    ('reversed_entry_id', '=', payment.move_id.id), ('state', '=', 'posted')])):
            raise ValidationError('Native payment must be paid, posted, unreversed, outbound LKR, and match the employee contact, date and amount.')

    def _reversal_evidence(self):
        self.ensure_one()
        if not self.env.user.has_group('account.group_account_readonly'):
            raise AccessError('Accounting read access is required for linked corrections.')
        payment = self.payment_id
        original = self.move_id
        if not original or payment.move_id != original:
            raise ValidationError('Native payment journal entry has changed. Review accounting evidence.')
        if payment.state == 'canceled' and original.state == 'cancel':
            return original
        if original.state != 'posted':
            raise ValidationError('Native payment must be canceled or fully reversed in Accounting first.')
        reversals = original.reversal_move_ids.filtered(lambda move: move.state == 'posted')
        if len(reversals) != 1:
            raise ValidationError('A single full native posted reversal is required.')
        reversal = reversals
        if reversal.reversal_move_ids.filtered(lambda move: move.state == 'posted'):
            raise ValidationError('Native reversal was itself reversed.')

        def lines(move, sign):
            return Counter((line.account_id.id, line.partner_id.id, line.currency_id.id,
                            line.company_currency_id.round(sign * line.balance),
                            line.currency_id.round(sign * line.amount_currency))
                           for line in move.line_ids)

        if lines(original, -1) != lines(reversal, 1):
            raise ValidationError('Native reversal does not fully offset the original payment.')
        return reversal

    @api.model
    def _match(self, kind, record_id, payment_id):
        require_payroll(self.env)
        if not self.env.user.has_group('account.group_account_readonly'):
            raise AccessError('Accounting read access is required to verify a payment.')
        if kind not in ('advance', 'settlement'):
            raise ValidationError('Select an advance or salary payment.')
        record = target_record(self.env, kind, record_id)
        lock_target(record)
        payment = self.env['account.payment'].search([
            ('id', '=', payment_id), ('company_id', '=', self.env.company.id),
        ], limit=1)
        if not payment:
            raise ValidationError('Native payment not found in the current company.')
        existing = record.payment_match_ids
        (existing or self)._check_payment(record, payment)
        if existing:
            if existing.payment_id != payment:
                raise ValidationError('This salary record already has a different native payment.')
            return existing
        if self.search_count([('payment_id', '=', payment.id)]):
            raise ValidationError('This native payment is already matched to another salary record.')
        return super().create({
            'company_id': record.company_id.id, 'employee_id': record.employee_id.id,
            kind + '_id': record.id, 'payment_id': payment.id, 'move_id': payment.move_id.id,
        })

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Use the authorized native payment verification action.')

    def write(self, vals):
        raise AccessError('Payment verification history cannot be edited.')

    def unlink(self):
        raise AccessError('Payment verification history cannot be deleted.')
