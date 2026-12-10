from odoo import models


class ExtensionNavigation(models.AbstractModel):
    _name = 'sat.extension.navigation'
    _description = 'Installed Saturday extension navigation'

    def _entries(self):
        """Trusted installed addons extend this private, request-user-scoped hook."""
        return []
