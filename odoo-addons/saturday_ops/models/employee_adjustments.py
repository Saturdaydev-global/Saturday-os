from collections import Counter
from math import isfinite

from odoo import Command, api, fields, models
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


def payment_matches(record):
    return record._payment_matches() if record._name == 'sat.employee.settlement' else record.payment_match_ids


def lock_settlements(records):
    # Lock all wage parents before advances, in deterministic order.
    for wage in records.wage_id.sorted('id'):
        wage._touch()
    for advance in records.advance_id.sorted('id'):
        advance._touch()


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
        if kind == 'settlement':
            matches = payment_matches(record)
            if matches and len(matches._settlements()) > 1:
                return self._correct_payment_group(record, matches, ref, reason)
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
            matches = payment_matches(record)
            if matches:
                native_reversal = matches._reversal_evidence().id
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

    def _correct_payment_group(self, selected, match, ref, reason):
        records = match._settlements()
        if len(ref) > 70:
            raise ValidationError('Use a correction reference of at most 70 characters for a grouped payment.')
        lock_settlements(records)
        if any(records.mapped('voided')):
            raise ValidationError('A grouped payment has already been corrected. Review correction history.')
        reversal = match._reversal_evidence()
        audit = self.browse()
        for record in records.sorted('id'):
            record_ref = ref if record == selected else f'{ref}/{record.id}'
            before = f'{record.paid_cents}/{record.deduction_cents}'
            record._void()
            created = super().create({
                'company_id': record.company_id.id, 'employee_id': record.employee_id.id,
                'kind': 'settlement', 'settlement_id': record.id, 'reference': record_ref,
                'reason': reason, 'before': before, 'after': 'Voided',
                'native_reversal_id': reversal.id,
            })
            if record == selected:
                audit = created
        return audit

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
    additional_settlement_ids = fields.Many2many(
        'sat.employee.settlement', 'sat_employee_payment_match_extra_rel',
        'match_id', 'settlement_id', readonly=True, check_company=True)
    payment_id = fields.Many2one('account.payment', required=True, check_company=True, ondelete='restrict', groups='account.group_account_readonly')
    move_id = fields.Many2one('account.move', required=True, check_company=True, ondelete='restrict', groups='account.group_account_readonly')
    _unique_payment = models.Constraint('UNIQUE(payment_id)', 'This native payment is already matched.')
    _unique_advance = models.Constraint('UNIQUE(advance_id)', 'This advance is already matched.')
    _unique_settlement = models.Constraint('UNIQUE(settlement_id)', 'This settlement is already matched.')
    _one_target = models.Constraint('CHECK ((advance_id IS NOT NULL) <> (settlement_id IS NOT NULL))', 'Select exactly one salary record.')

    def _settlements(self):
        self.ensure_one()
        return self.settlement_id | self.additional_settlement_ids

    @api.model
    def _validate_payment(self, records, payment):
        first = records[0]
        is_advance = records._name == 'sat.employee.advance'
        expected = sum(records.mapped('amount_cents' if is_advance else 'paid_cents'))
        if (not expected or any(records.mapped('voided'))
                or any(not (r.amount_cents if is_advance else r.paid_cents) for r in records)
                or any(r.employee_id != first.employee_id or r.company_id != first.company_id
                       or r.day != first.day for r in records)
                or not first.employee_id.work_contact_id
                or payment.company_id != first.company_id or payment.currency_id.name != 'LKR'
                or payment.payment_type != 'outbound' or payment.partner_id != first.employee_id.work_contact_id
                or payment.date != first.day or payment.state != 'paid'
                or not payment.move_id or payment.move_id.state != 'posted'
                or payment.journal_id != payment.move_id.journal_id
                or payment.journal_id.company_id != first.company_id
                or (self and self.move_id != payment.move_id)
                or payment.currency_id.compare_amounts(payment.amount, expected / 100) != 0
                or self.env['account.move'].search_count([
                    ('reversed_entry_id', '=', payment.move_id.id), ('state', '=', 'posted')])):
            raise ValidationError('Native payment must be paid, posted, unreversed, outbound LKR, and match the employee contact, date, journal and total allocated amount.')

    @api.model
    def _check_payment(self, record, payment):
        records = record
        if self:
            records = self.advance_id if record._name == 'sat.employee.advance' else self._settlements()
            if record not in records:
                raise ValidationError('Salary record does not belong to this native payment match.')
        self._validate_payment(records, payment)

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
    def _match(self, kind, record_id, payment_id, additional_ids=()):
        require_payroll(self.env)
        if not self.env.user.has_group('account.group_account_readonly'):
            raise AccessError('Accounting read access is required to verify a payment.')
        if kind not in ('advance', 'settlement') or (kind != 'settlement' and additional_ids):
            raise ValidationError('Select an advance or salary payment.')
        record = target_record(self.env, kind, record_id)
        records = record
        if kind == 'settlement':
            if len(additional_ids) > 49 or len(set(additional_ids)) != len(additional_ids) or record_id in additional_ids:
                raise ValidationError('Select up to 50 distinct salary settlements.')
            for extra_id in additional_ids:
                extra = target_record(self.env, kind, extra_id)
                if extra.employee_id != record.employee_id or extra.day != record.day:
                    raise ValidationError('Allocate only settlements for the same employee and payment date.')
                records |= extra
            lock_settlements(records)
        else:
            lock_target(record)
        payment = self.env['account.payment'].search([
            ('id', '=', payment_id), ('company_id', '=', self.env.company.id),
        ], limit=1)
        if not payment:
            raise ValidationError('Native payment not found in the current company.')
        existing = self.browse()
        for item in records:
            existing |= payment_matches(item)
        if existing:
            if len(existing) != 1 or existing.payment_id != payment:
                raise ValidationError('A salary record already has a different native payment.')
            matched = existing.advance_id if kind == 'advance' else existing._settlements()
            if matched != records:
                raise ValidationError('Native payment already matched to a different allocation set.')
            existing._validate_payment(records, payment)
            return existing
        self._validate_payment(records, payment)
        if self.search_count([('payment_id', '=', payment.id)]):
            raise ValidationError('This native payment is already matched to another salary record.')
        return super().create({
            'company_id': record.company_id.id, 'employee_id': record.employee_id.id,
            kind + '_id': record.id, 'payment_id': payment.id, 'move_id': payment.move_id.id,
            'additional_settlement_ids': [Command.set((records - record).ids)] if kind == 'settlement' else [],
        })

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Use the authorized native payment verification action.')

    def write(self, vals):
        raise AccessError('Payment verification history cannot be edited.')

    def unlink(self):
        raise AccessError('Payment verification history cannot be deleted.')
