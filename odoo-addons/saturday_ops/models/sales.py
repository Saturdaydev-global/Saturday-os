from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    sat_sale_key = fields.Char(copy=False, readonly=True, index=True)
    sat_sale_hash = fields.Char(copy=False, readonly=True)
    _sat_sale_key_unique = models.Constraint(
        'UNIQUE(company_id, sat_sale_key)', 'This bill request already exists.')


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    sat_sale_key = fields.Char(copy=False, readonly=True, index=True)
    sat_sale_hash = fields.Char(copy=False, readonly=True)
    _sat_sale_key_unique = models.Constraint(
        'UNIQUE(company_id, sat_sale_key)', 'This payment request already exists.')
