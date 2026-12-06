from odoo import fields, models


class Attendance(models.Model):
    _inherit = 'hr.attendance'

    sat_check_in_key = fields.Char(copy=False, readonly=True, index=True)
    _sat_check_in_unique = models.Constraint(
        'UNIQUE(employee_id, sat_check_in_key)', 'This arrival was already recorded.')
    _sat_one_open = models.UniqueIndex(
        '(employee_id) WHERE check_out IS NULL', 'An open attendance already exists.')
