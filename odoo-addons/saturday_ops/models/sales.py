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
    sat_correction_key = fields.Char(copy=False, readonly=True, index=True)
    sat_correction_hash = fields.Char(copy=False, readonly=True)
    sat_credit_note_id = fields.Many2one('account.move', copy=False, readonly=True, check_company=True, ondelete='restrict')
    sat_return_done = fields.Boolean(copy=False, readonly=True)
    _sat_correction_unique = models.Constraint(
        'UNIQUE(company_id, sat_correction_key)', 'This correction request already exists.')
    _sat_sale_key_unique = models.Constraint(
        'UNIQUE(company_id, sat_sale_key)', 'This bill request already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        metadata = {'sat_correction_key': False, 'sat_correction_hash': False,
                    'sat_credit_note_id': False, 'sat_return_done': False}
        if any(metadata.keys() & vals.keys() for vals in vals_list):
            raise AccessError('Correction metadata is managed by Saturday OS.')
        return super().create([dict(vals, **metadata) for vals in unkeyed_values(self, vals_list)])

    def write(self, vals):
        if {'sat_correction_key', 'sat_correction_hash', 'sat_credit_note_id', 'sat_return_done'} & vals.keys():
            raise AccessError('Correction metadata is immutable.')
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


    def _sat_set_correction(self, key, fingerprint, credit, returned):
        self.ensure_one()
        self.check_access('write')
        if not all(self.env.user.has_group(group) for group in (
                'sales_team.group_sale_manager', 'stock.group_stock_manager', 'account.group_account_manager')):
            raise AccessError('Sales, stock and accounting manager permission is required.')
        if self.sat_correction_key:
            raise AccessError('Correction metadata is immutable.')
        return super().write({'sat_correction_key': key, 'sat_correction_hash': fingerprint,
                              'sat_credit_note_id': credit.id, 'sat_return_done': returned})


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


class AccountMove(models.Model):
    _inherit = 'account.move'

    sat_return_key = fields.Char(copy=False, readonly=True, index=True)
    sat_return_hash = fields.Char(copy=False, readonly=True)
    _sat_return_unique = models.Constraint(
        'UNIQUE(company_id, sat_return_key)', 'This customer return is already recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        if any({'sat_return_key', 'sat_return_hash'} & vals.keys() for vals in vals_list):
            raise AccessError('Return request metadata is managed by Saturday OS.')
        return super().create([dict(vals, sat_return_key=False, sat_return_hash=False) for vals in vals_list])

    def write(self, vals):
        if {'sat_return_key', 'sat_return_hash'} & vals.keys():
            raise AccessError('Return request metadata is immutable.')
        if self.filtered('sat_return_key') and {'company_id', 'reversed_entry_id', 'move_type'} & vals.keys():
            raise AccessError('A recorded return cannot change its invoice identity.')
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _sat_preserve_return(self):
        if self.filtered('sat_return_key'):
            raise AccessError('Reverse the credit note rather than deleting its return request.')

    def _sat_set_return_request(self, key, fingerprint):
        self.ensure_one()
        self.check_access('write')
        if self.sat_return_key or not all(self.env.user.has_group(group) for group in (
                'sales_team.group_sale_manager', 'stock.group_stock_manager', 'account.group_account_manager')):
            raise AccessError('Manager permission is required and return request metadata is immutable.')
        return super().write({'sat_return_key': key, 'sat_return_hash': fingerprint})
