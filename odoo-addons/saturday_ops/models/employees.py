from odoo import fields, models
from odoo.exceptions import AccessError


class Attendance(models.Model):
    _inherit = 'hr.attendance'

    sat_check_in_key = fields.Char(copy=False, readonly=True, index=True)
    _sat_check_in_unique = models.Constraint(
        'UNIQUE(employee_id, sat_check_in_key)', 'This arrival was already recorded.')
    _sat_one_open = models.UniqueIndex(
        '(employee_id) WHERE check_out IS NULL', 'An open attendance already exists.')


class Employee(models.Model):
    _inherit = 'hr.employee'

    sat_directory_key = fields.Char(copy=False, readonly=True, groups='hr.group_hr_manager')
    _sat_directory_unique = models.Constraint(
        'UNIQUE(company_id, sat_directory_key)', 'This employee creation was already recorded.')

    def write(self, vals):
        if 'sat_directory_key' in vals:
            raise AccessError('Employee creation references are immutable.')
        return super().write(vals)
