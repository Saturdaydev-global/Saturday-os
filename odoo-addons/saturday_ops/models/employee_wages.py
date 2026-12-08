from datetime import datetime
from math import isfinite
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


# Integer LKR cents keep the recording and allocation totals exact.
MAX_CENTS = 1_000_000_000


def require_payroll(env):
    if not env.su and not env.user.has_group('hr.group_hr_manager'):
        raise AccessError('Salary recording requires HR administrator access.')


def cents(value):
    if type(value) is not int or not 0 <= value <= MAX_CENTS:
        raise ValidationError('Enter a valid LKR amount with at most two decimals.')
    return value


def business_today():
    return datetime.now(ZoneInfo('Asia/Colombo')).date()


def day(value):
    try:
        result = fields.Date.to_date(value)
    except (ValueError, TypeError):
        raise ValidationError('Enter a valid date.') from None
    if not result or result > business_today():
        raise ValidationError('Enter a date no later than today.')
    return result


def reference(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100:
        raise ValidationError('Enter a unique payment or advance reference.')
    return value.strip().upper()


def company_employee(env, employee_id):
    employee = env['hr.employee'].with_context(active_test=False).search([
        ('id', '=', employee_id), ('company_id', '=', env.company.id),
    ], limit=1)
    if not employee:
        raise ValidationError('Employee not found in the current company.')
    return employee


class EmployeeWage(models.Model):
    _name = 'sat.employee.wage'
    _description = 'Approved daily wage'
    _order = 'day desc, id desc'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    employee_id = fields.Many2one('hr.employee', required=True, ondelete='restrict', check_company=True, index=True)
    day = fields.Date(required=True, index=True)
    base_cents = fields.Integer(required=True)
    overtime_hours = fields.Float()
    overtime_cents = fields.Integer()
    gross_cents = fields.Integer(compute='_compute_totals', store=True)
    paid_cents = fields.Integer(compute='_compute_totals', store=True)
    deducted_cents = fields.Integer(compute='_compute_totals', store=True)
    outstanding_cents = fields.Integer(compute='_compute_totals', store=True)
    settlement_ids = fields.One2many('sat.employee.settlement', 'wage_id', readonly=True)
    revision = fields.Integer(readonly=True, default=0)
    _one_per_day = models.Constraint(
        'UNIQUE(company_id, employee_id, day)', 'A wage already exists for this employee and date.')

    @api.depends('base_cents', 'overtime_cents', 'settlement_ids.paid_cents', 'settlement_ids.deduction_cents', 'settlement_ids.voided')
    def _compute_totals(self):
        for wage in self:
            wage.gross_cents = wage.base_cents + wage.overtime_cents
            active = wage.settlement_ids.filtered(lambda line: not line.voided)
            wage.paid_cents = sum(active.mapped('paid_cents'))
            wage.deducted_cents = sum(active.mapped('deduction_cents'))
            wage.outstanding_cents = wage.gross_cents - wage.paid_cents - wage.deducted_cents

    @api.model_create_multi
    def create(self, vals_list):
        require_payroll(self.env)
        clean = []
        for vals in vals_list:
            employee = company_employee(self.env, vals.get('employee_id'))
            hours = vals.get('overtime_hours', 0)
            if type(hours) not in (float, int) or not isfinite(hours) or not 0 <= hours <= 24:
                raise ValidationError('Approved overtime hours must be between zero and 24.')
            base = cents(vals.get('base_cents'))
            overtime = cents(vals.get('overtime_cents', 0))
            if not hours and overtime:
                raise ValidationError('Enter the approved overtime hours.')
            clean.append({
                'company_id': self.env.company.id, 'employee_id': employee.id,
                'day': day(vals.get('day')), 'base_cents': base,
                'overtime_hours': hours, 'overtime_cents': overtime,
                'settlement_ids': [], 'revision': 0,
            })
        return super().create(clean)

    def write(self, vals):
        raise AccessError('Approved wage records cannot be edited.')

    def unlink(self):
        raise AccessError('Approved wage records cannot be deleted.')

    def _touch(self):
        self.ensure_one()
        # Update the parent row to serialize allocations under repeatable read.
        super().write({'revision': self.revision + 1})
        self.flush_recordset(['revision'])


    def _apply_correction(self, values):
        self.ensure_one()
        return super().write(values)


class EmployeeAdvance(models.Model):
    _name = 'sat.employee.advance'
    _description = 'Recorded salary advance'
    _order = 'day desc, id desc'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    employee_id = fields.Many2one('hr.employee', required=True, ondelete='restrict', check_company=True, index=True)
    day = fields.Date(required=True)
    reference = fields.Char(required=True)
    amount_cents = fields.Integer(required=True)
    voided = fields.Boolean(readonly=True, default=False)
    payment_match_ids = fields.One2many('sat.employee.payment.match', 'advance_id', readonly=True)
    settlement_ids = fields.One2many('sat.employee.settlement', 'advance_id', readonly=True)
    remaining_cents = fields.Integer(compute='_compute_remaining', store=True)
    revision = fields.Integer(readonly=True, default=0)
    _unique_reference = models.Constraint(
        'UNIQUE(company_id, reference)', 'This advance reference has already been recorded.')

    @api.depends('amount_cents', 'voided', 'settlement_ids.deduction_cents', 'settlement_ids.voided')
    def _compute_remaining(self):
        for advance in self:
            active = advance.settlement_ids.filtered(lambda line: not line.voided)
            advance.remaining_cents = 0 if advance.voided else advance.amount_cents - sum(active.mapped('deduction_cents'))

    @api.model_create_multi
    def create(self, vals_list):
        require_payroll(self.env)
        clean = []
        for vals in vals_list:
            employee = company_employee(self.env, vals.get('employee_id'))
            amount = cents(vals.get('amount_cents'))
            if not amount:
                raise ValidationError('Advance must be greater than zero.')
            clean.append({
                'company_id': self.env.company.id, 'employee_id': employee.id,
                'day': day(vals.get('day')), 'reference': reference(vals.get('reference')),
                'amount_cents': amount, 'settlement_ids': [], 'revision': 0,
                'voided': False, 'payment_match_ids': [],
            })
        return super().create(clean)

    def write(self, vals):
        raise AccessError('Recorded advances cannot be edited.')

    def unlink(self):
        raise AccessError('Recorded advances cannot be deleted.')

    def _touch(self):
        self.ensure_one()
        super().write({'revision': self.revision + 1})
        self.flush_recordset(['revision'])


    def _void(self):
        self.ensure_one()
        return super().write({'voided': True})


class EmployeeSettlement(models.Model):
    _name = 'sat.employee.settlement'
    _description = 'Recorded salary payment and advance deduction'
    _order = 'day desc, id desc'
    _check_company_auto = True

    wage_id = fields.Many2one('sat.employee.wage', required=True, ondelete='restrict', check_company=True, index=True)
    company_id = fields.Many2one(related='wage_id.company_id', store=True, readonly=True, index=True)
    employee_id = fields.Many2one(related='wage_id.employee_id', store=True, readonly=True, index=True)
    day = fields.Date(required=True)
    reference = fields.Char(required=True)
    paid_cents = fields.Integer()
    voided = fields.Boolean(readonly=True, default=False)
    payment_match_ids = fields.One2many('sat.employee.payment.match', 'settlement_id', readonly=True)
    additional_payment_match_ids = fields.Many2many(
        'sat.employee.payment.match', 'sat_employee_payment_match_extra_rel',
        'settlement_id', 'match_id', readonly=True)

    def _payment_matches(self):
        self.ensure_one()
        return self.payment_match_ids | self.additional_payment_match_ids

    advance_id = fields.Many2one('sat.employee.advance', ondelete='restrict', check_company=True, index=True)
    deduction_cents = fields.Integer()
    _unique_reference = models.Constraint(
        'UNIQUE(company_id, reference)', 'This salary payment reference has already been recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        require_payroll(self.env)
        result = self.browse()
        for vals in vals_list:
            company = self.env.company
            wage = self.env['sat.employee.wage'].search([
                ('id', '=', vals.get('wage_id')), ('company_id', '=', company.id),
            ], limit=1)
            if not wage:
                raise ValidationError('Wage not found in the current company.')
            paid = cents(vals.get('paid_cents', 0))
            deduction = cents(vals.get('deduction_cents', 0))
            if not paid and not deduction:
                raise ValidationError('Record a payment or an approved deduction.')
            payment_day = day(vals.get('day'))
            if payment_day < wage.day:
                raise ValidationError('Settlement date cannot precede the wage date.')
            wage._touch()
            existing = self.search([('wage_id', '=', wage.id), ('voided', '=', False)])
            remaining = wage.base_cents + wage.overtime_cents - sum(
                line.paid_cents + line.deduction_cents for line in existing)
            if paid + deduction > remaining:
                raise ValidationError('Payment and deduction exceed the outstanding wage.')
            advance = self.env['sat.employee.advance'].browse()
            if deduction:
                advance = self.env['sat.employee.advance'].search([
                    ('id', '=', vals.get('advance_id')), ('company_id', '=', company.id),
                    ('employee_id', '=', wage.employee_id.id),
                ], limit=1)
                if not advance or advance.day > payment_day or advance.voided:
                    raise ValidationError('Select an advance already issued to this employee.')
                advance._touch()
                deductions = self.search([('advance_id', '=', advance.id), ('voided', '=', False)])
                if deduction > advance.amount_cents - sum(deductions.mapped('deduction_cents')):
                    raise ValidationError('Deduction exceeds the remaining advance.')
            elif vals.get('advance_id'):
                raise ValidationError('Enter the deduction amount or remove the advance.')
            result |= super().create({
                'wage_id': wage.id, 'company_id': company.id, 'employee_id': wage.employee_id.id,
                'day': payment_day, 'reference': reference(vals.get('reference')),
                'paid_cents': paid, 'advance_id': advance.id or False, 'deduction_cents': deduction,
                'voided': False, 'payment_match_ids': [], 'additional_payment_match_ids': [],
            })
        return result

    def write(self, vals):
        raise AccessError('Recorded settlements cannot be edited.')

    def unlink(self):
        raise AccessError('Recorded settlements cannot be deleted.')

    def _void(self):
        self.ensure_one()
        return super().write({'voided': True})
