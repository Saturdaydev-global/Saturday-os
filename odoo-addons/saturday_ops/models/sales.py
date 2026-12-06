from odoo import api, fields, models
from odoo.exceptions import AccessError

REQUEST_FIELDS = {'sat_sale_key', 'sat_sale_hash'}


def unkeyed_values(model, vals_list):
    if any('default_' + field in model.env.context for field in REQUEST_FIELDS):
        raise AccessError('Sales request metadata cannot be supplied as defaults.')
    if any(REQUEST_FIELDS.intersection(vals) for vals in vals_list):
        raise AccessError('Sales request metadata is managed by Saturday OS.')
    # Explicit false values also suppress persisted ir.default values.
    return [dict(vals, sat_sale_key=False, sat_sale_hash=False) for vals in vals_list]


def protect_write(records, vals):
    if REQUEST_FIELDS.intersection(vals):
        raise AccessError('Sales request metadata is immutable.')
    if 'company_id' in vals and any(
            record.sat_sale_key and record.company_id.id != vals['company_id'] for record in records):
        raise AccessError('A keyed sales record cannot change company.')


def protect_unlink(records):
    if any(records.mapped('sat_sale_key')):
        raise AccessError('Use native cancellation or reversal instead of deleting a keyed sales record.')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    sat_sale_key = fields.Char(copy=False, readonly=True, index=True)
    sat_sale_hash = fields.Char(copy=False, readonly=True)
    _sat_sale_key_unique = models.Constraint(
        'UNIQUE(company_id, sat_sale_key)', 'This bill request already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        return super().create(unkeyed_values(self, vals_list))

    def write(self, vals):
        protect_write(self, vals)
        return super().write(vals)

    def unlink(self):
        protect_unlink(self)
        return super().unlink()

    def _sat_set_request(self, key, fingerprint):
        self.ensure_one()
        self.check_access('write')
        if self.sat_sale_key or self.sat_sale_hash:
            raise AccessError('Sales request metadata is immutable.')
        return super().write({'sat_sale_key': key, 'sat_sale_hash': fingerprint})


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    sat_sale_key = fields.Char(copy=False, readonly=True, index=True)
    sat_sale_hash = fields.Char(copy=False, readonly=True)
    _sat_sale_key_unique = models.Constraint(
        'UNIQUE(company_id, sat_sale_key)', 'This payment request already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        return super().create(unkeyed_values(self, vals_list))

    def write(self, vals):
        protect_write(self, vals)
        if 'journal_id' in vals and any(
                payment.sat_sale_key and payment.journal_id.id != vals['journal_id'] for payment in self):
            raise AccessError('Reverse a keyed payment instead of changing its journal.')
        return super().write(vals)

    def unlink(self):
        protect_unlink(self)
        return super().unlink()

    def _sat_set_request(self, key, fingerprint):
        self.ensure_one()
        self.check_access('write')
        if self.sat_sale_key or self.sat_sale_hash:
            raise AccessError('Sales request metadata is immutable.')
        return super().write({'sat_sale_key': key, 'sat_sale_hash': fingerprint})
