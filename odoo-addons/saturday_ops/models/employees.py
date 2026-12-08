from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


_NATIVE_AUTOMATION = object()


class Attendance(models.Model):
    _inherit = 'hr.attendance'

    sat_check_in_key = fields.Char(copy=False, readonly=True, index=True)
    _sat_check_in_unique = models.Constraint(
        'UNIQUE(employee_id, sat_check_in_key)', 'This arrival was already recorded.')
    _sat_one_open = models.UniqueIndex(
        '(employee_id) WHERE check_out IS NULL', 'An open attendance already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        employee_model = self.env['hr.employee']
        default_employee = None
        if any('employee_id' not in vals for vals in vals_list):
            default_employee = self.default_get(['employee_id']).get('employee_id')
        vals_list = [dict(vals, employee_id=default_employee) if 'employee_id' not in vals else vals
                     for vals in vals_list]
        employees = employee_model.browse(list({vals['employee_id'] for vals in vals_list if vals.get('employee_id')}))
        self._sat_serialize_employees(employees)
        records = super().create(vals_list)
        records._sat_check_active()
        return records

    def write(self, vals):
        if 'sat_check_in_key' in vals:
            raise AccessError('Arrival request references are immutable.')
        if self.env.context.get('_sat_native_automation') is not _NATIVE_AUTOMATION:
            for record in self:
                if ('employee_id' in vals and vals['employee_id'] != record.employee_id.id
                        or 'check_in' in vals and fields.Datetime.to_datetime(vals['check_in']) != record.check_in
                        or record.check_out and 'check_out' in vals
                        and (fields.Datetime.to_datetime(vals['check_out']) or False) != record.check_out):
                    raise ValidationError('Use Attendance reports to correct recorded attendance with a reason.')
        return self._sat_write_times(vals)

    def _sat_correct_times(self, arrival, departure):
        self.ensure_one()
        if not (self.env.user.has_group('hr.group_hr_manager') and
                self.env.user.has_group('hr_attendance.group_hr_attendance_user')):
            raise AccessError('HR and attendance permissions are required.')
        if self.employee_id.company_id != self.env.company:
            raise AccessError('Attendance belongs to a different company.')
        return self._sat_write_times({'check_in': arrival, 'check_out': departure})

    def _cron_auto_check_out(self):
        # Preserve Odoo's internal two-step automatic checkout. An RPC
        # context cannot supply this process-local identity sentinel.
        return super(Attendance, self.with_context(_sat_native_automation=_NATIVE_AUTOMATION))._cron_auto_check_out()

    def _cron_absence_detection(self):
        return super(Attendance, self.with_context(_sat_native_automation=_NATIVE_AUTOMATION))._cron_absence_detection()

    @api.ondelete(at_uninstall=False)
    def _sat_preserve_attendance(self):
        if self.env.context.get('_sat_native_automation') is not _NATIVE_AUTOMATION:
            raise ValidationError('Attendance history cannot be deleted. Use an audited correction.')

    def _sat_write_times(self, vals):
        relevant = bool({'employee_id', 'check_in', 'check_out'} & set(vals))
        if relevant:
            self.check_access('write')
            employees = self.employee_id
            if vals.get('employee_id'):
                employees |= self.env['hr.employee'].browse(vals['employee_id'])
            self._sat_serialize_employees(employees)
        result = super().write(vals)
        if relevant:
            self._sat_check_active()
        return result

    def _sat_serialize_employees(self, employees):
        # Acquire the employee write before native attendance/overtime writes.
        # Otherwise two corrections can lock different attendance rows and
        # deadlock while Odoo recomputes the same employee's overtime lines.
        # Native HR search falls back to hr.employee.public for attendance
        # officers who do not have private HR read permission.
        visible = self.env['hr.employee'].with_context(active_test=False).search([
            ('id', 'in', employees.ids)])
        if set(visible.ids) != set(employees.ids):
            raise AccessError('Employee is not accessible.')
        for employee in visible.sorted('id'):
            employee._sat_touch_attendance()

    def _sat_check_active(self):
        if any(not record.check_out and not record.employee_id.active for record in self):
            raise ValidationError('An inactive employee cannot have open attendance.')


class Employee(models.Model):
    _inherit = 'hr.employee'

    sat_directory_key = fields.Char(copy=False, readonly=True, groups='hr.group_hr_manager')
    sat_attendance_revision = fields.Integer(default=0, copy=False, readonly=True, groups='hr.group_hr_manager')
    _sat_directory_unique = models.Constraint(
        'UNIQUE(company_id, sat_directory_key)', 'This employee creation was already recorded.')

    def _sat_touch_attendance(self):
        self.ensure_one()
        # Internal consistency marker only, after attendance access checks.
        # Native create rules still apply to the insert in the same transaction.
        # No elevated business data is returned.
        employee = self.sudo()
        super(Employee, employee).write({'sat_attendance_revision': employee.sat_attendance_revision + 1})
        employee.flush_recordset(['sat_attendance_revision'])

    @api.ondelete(at_uninstall=False)
    def _sat_preserve_employee_history(self):
        if self.env['hr.attendance'].sudo().search_count([('employee_id', 'in', self.ids)], limit=1):
            raise ValidationError('Archive employees to preserve attendance history.')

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
