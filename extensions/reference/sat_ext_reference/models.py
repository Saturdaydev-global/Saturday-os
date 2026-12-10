from odoo import fields, models


class Partner(models.Model):
    _inherit = 'res.partner'

    sat_reference_label = fields.Char(groups='sat_ext_reference.group_reference_user,base.group_system')


class Company(models.Model):
    _inherit = 'res.company'

    sat_reference_enabled = fields.Boolean(string='Enable reference report', default=False)


class ExtensionNavigation(models.AbstractModel):
    _inherit = 'sat.extension.navigation'

    def _reference_allowed(self):
        return (self.env.user.has_group('sat_ext_reference.group_reference_user')
                and self.env.company.sat_reference_enabled)

    def _entries(self):
        entries = super()._entries()
        if self._reference_allowed():
            entries.append({'key': 'reference', 'name': 'Reference report',
                            'href': '/sat/extensions/reference'})
        return entries

class Settings(models.TransientModel):
    _inherit = 'res.config.settings'

    sat_reference_enabled = fields.Boolean(related='company_id.sat_reference_enabled', readonly=False)
