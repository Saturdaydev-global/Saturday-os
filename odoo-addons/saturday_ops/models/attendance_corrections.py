from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class AttendanceCorrection(models.Model):
    _name = 'sat.attendance.correction'
    _description = 'Attendance correction evidence'
    _order = 'id desc'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    employee_id = fields.Many2one('hr.employee', required=True, ondelete='restrict', check_company=True)
    attendance_id = fields.Many2one('hr.attendance', required=True, ondelete='restrict', index=True)
    reason = fields.Char(required=True)
    reference = fields.Char(required=True)
    before_in = fields.Datetime(required=True)
    before_out = fields.Datetime()
    after_in = fields.Datetime(required=True)
    after_out = fields.Datetime()
    _unique_reference = models.Constraint('UNIQUE(company_id, reference)', 'This attendance correction already exists.')

    @api.model
    def _correct(self, attendance, ref, reason, arrival, departure):
        env = self.env
        if not (env.user.has_group('hr.group_hr_manager') and
                env.user.has_group('hr_attendance.group_hr_attendance_user')):
            raise AccessError('HR and attendance permissions are required.')
        if attendance.employee_id.company_id != env.company:
            raise ValidationError('Attendance belongs to a different company.')
        if not isinstance(ref, str) or not 1 <= len(ref) <= 100:
            raise ValidationError('Enter a correction reference.')
        if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
            raise ValidationError('Enter a correction reason.')
        reason = reason.strip()
        existing = self.search([('company_id', '=', env.company.id), ('reference', '=', ref)], limit=1)
        if existing:
            if (existing.attendance_id != attendance or existing.reason != reason or
                    existing.after_in != arrival or existing.after_out != departure):
                raise ValidationError('Correction reference already used for different details.')
            return existing
        attendance.check_access('write')
        # The native write takes the employee serialization marker first.
        # Do not lock an individual attendance ahead of that marker.
        now = fields.Datetime.now()
        if not arrival or arrival > now or (departure and (departure <= arrival or departure > now)):
            raise ValidationError('Enter a valid past arrival and later departure.')
        if attendance.check_out and not departure:
            raise ValidationError('A completed attendance cannot be reopened by this correction.')
        before = {'before_in': attendance.check_in, 'before_out': attendance.check_out}
        if attendance.check_in == arrival and attendance.check_out == departure:
            raise ValidationError('No attendance change was entered.')
        # Native attendance checks enforce valid times and nonoverlap. The existing
        # database uniqueness index remains authoritative for open attendance.
        attendance._sat_correct_times(arrival, departure)
        return super().create({
            'company_id': env.company.id, 'employee_id': attendance.employee_id.id,
            'attendance_id': attendance.id, 'reason': reason, 'reference': ref,
            'after_in': arrival, 'after_out': departure, **before,
        })

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Use the authorized attendance correction action.')

    def write(self, vals):
        raise AccessError('Attendance correction evidence cannot be edited.')

    def unlink(self):
        raise AccessError('Attendance correction evidence cannot be deleted.')
