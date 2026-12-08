from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class Attendance(models.Model):
    _inherit = 'hr.attendance'

    sat_check_in_key = fields.Char(copy=False, readonly=True, index=True)
    _sat_check_in_unique = models.Constraint(
        'UNIQUE(employee_id, sat_check_in_key)', 'This arrival was already recorded.')
    _sat_one_open = models.UniqueIndex(
        '(employee_id) WHERE check_out IS NULL', 'An open attendance already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sat_check_and_touch(records.employee_id)
        return records

    def write(self, vals):
        relevant = bool({'employee_id', 'check_in', 'check_out'} & set(vals))
        previous = self.employee_id if relevant else self.env['hr.employee']
        result = super().write(vals)
        if relevant:
            self._sat_check_and_touch(previous | self.employee_id)
        return result

    def _sat_check_and_touch(self, employees):
        if any(not record.check_out and not record.employee_id.active for record in self):
            raise ValidationError('An inactive employee cannot have open attendance.')
        for employee in employees.sorted('id'):
            employee._sat_touch_attendance()


class Employee(models.Model):
    _inherit = 'hr.employee'

    sat_directory_key = fields.Char(copy=False, readonly=True, groups='hr.group_hr_manager')
    sat_attendance_revision = fields.Integer(default=0, copy=False, readonly=True, groups='hr.group_hr_manager')
    _sat_directory_unique = models.Constraint(
        'UNIQUE(company_id, sat_directory_key)', 'This employee creation was already recorded.')

    def _sat_touch_attendance(self):
        self.ensure_one()
        # Internal consistency marker only, after native attendance ACLs have
        # authorized the mutation. No elevated business data is returned.
        employee = self.sudo()
        super(Employee, employee).write({'sat_attendance_revision': employee.sat_attendance_revision + 1})
        employee.flush_recordset(['sat_attendance_revision'])

    def write(self, vals):
        if {'sat_directory_key', 'sat_attendance_revision'} & set(vals):
            raise AccessError('Employee creation and attendance references are immutable.')
        if 'active' in vals and not vals['active']:
            self.check_access('write')
            for employee in self.sorted('id'):
                employee._sat_touch_attendance()
                # An integrity existence check must include attendance outside
                # the operator's read rules; never disclose those records.
                if self.env['hr.attendance'].sudo().search_count([
                        ('employee_id', '=', employee.id), ('check_out', '=', False)], limit=1):
                    raise ValidationError('Record departure before making this employee inactive.')
        return super().write(vals)
