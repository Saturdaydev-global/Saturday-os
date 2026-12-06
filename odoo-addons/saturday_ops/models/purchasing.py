from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    sat_raw_material = fields.Boolean(string='Raw material', index=True)

    @api.constrains('sat_raw_material', 'is_storable', 'purchase_ok')
    def _check_raw_material(self):
        for product in self.filtered('sat_raw_material'):
            if not product.is_storable or not product.purchase_ok:
                raise ValidationError(_('Raw materials must be purchasable, tracked goods.'))


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def button_confirm(self):
        for order in self:
            if (order.order_line.product_id.filtered('sat_raw_material')
                    and order.currency_id.name != 'LKR'):
                raise ValidationError(_('Raw material purchases must use LKR.'))
        return super().button_confirm()

    def action_create_invoice(self, attachment_ids=False):
        orders = self.filtered(lambda order: order.order_line.product_id.filtered('sat_raw_material'))
        if orders:
            orders.check_access('read')
            orders.lock_for_update(allow_referencing=True)
            orders.invalidate_recordset(['invoice_status'])
            if any(order.invoice_status != 'to invoice' for order in orders):
                raise UserError(_('No received material quantities remain to be billed.'))
        return super().action_create_invoice(attachment_ids=attachment_ids)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    sat_delivery_note = fields.Char(string='Delivery note', copy=False)
    sat_supplier_representative = fields.Char(string='Supplier representative', copy=False)
    sat_receiving_employee_id = fields.Many2one(
        'hr.employee.public', string='Receiving employee', check_company=True, copy=False)

    _sat_delivery_note_unique = models.Constraint(
        'UNIQUE(company_id, partner_id, sat_delivery_note)',
        'This supplier delivery note is already recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'sat_delivery_note' in vals:
                vals['sat_delivery_note'] = (vals['sat_delivery_note'] or '').strip() or False
        return super().create(vals_list)

    def write(self, vals):
        evidence = {'sat_delivery_note', 'sat_supplier_representative', 'sat_receiving_employee_id'}
        if evidence.intersection(vals) and any(p.state == 'done' for p in self):
            raise ValidationError(_('Receipt evidence cannot be changed after validation.'))
        if 'sat_delivery_note' in vals:
            vals = dict(vals, sat_delivery_note=(vals['sat_delivery_note'] or '').strip() or False)
        return super().write(vals)

    def _action_done(self):
        for picking in self.filtered(lambda p: p.state not in ('done', 'cancel')):
            if (picking.picking_type_code == 'incoming' and picking.purchase_id
                    and picking.move_ids.product_id.filtered('sat_raw_material')):
                if not (picking.sat_delivery_note and
                        (picking.sat_supplier_representative or '').strip() and
                        picking.sat_receiving_employee_id):
                    raise ValidationError(_('Enter the delivery note, supplier representative and receiving employee.'))
        return super()._action_done()


class UtilityAccount(models.Model):
    _name = 'saturday.utility.account'
    _description = 'Utility account'
    _order = 'kind, name'
    _check_company_auto = True

    name = fields.Char(required=True)
    kind = fields.Selection([('water', 'Water'), ('electricity', 'Electricity')], required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    partner_id = fields.Many2one('res.partner', string='Supplier', required=True, check_company=True)
    account_reference = fields.Char(string='Account number', required=True)
    active = fields.Boolean(default=True)

    _sat_utility_reference_unique = models.Constraint(
        'UNIQUE(company_id, kind, account_reference)',
        'This utility account number is already configured.')


class AccountMove(models.Model):
    _inherit = 'account.move'

    sat_utility_account_id = fields.Many2one(
        'saturday.utility.account', string='Utility account', check_company=True,
        copy=False, ondelete='restrict')
    sat_billing_month = fields.Date(string='Billing month', copy=False)

    _sat_utility_month_unique = models.Constraint(
        'UNIQUE(company_id, sat_utility_account_id, sat_billing_month)',
        'A bill for this utility account and month already exists.')

    @api.onchange('sat_utility_account_id')
    def _onchange_sat_utility_account(self):
        if self.sat_utility_account_id:
            self.partner_id = self.sat_utility_account_id.partner_id
            self.currency_id = self.env.ref('base.LKR')

    @api.constrains('sat_utility_account_id', 'sat_billing_month', 'move_type',
                    'company_id', 'partner_id', 'currency_id')
    def _check_utility_bill(self):
        for bill in self:
            account = bill.sat_utility_account_id
            if not account and not bill.sat_billing_month:
                continue
            if not account or not bill.sat_billing_month:
                raise ValidationError(_('Select a utility account and billing month.'))
            if bill.sat_billing_month.day != 1:
                raise ValidationError(_('Use the first day of the billing month.'))
            if (bill.move_type != 'in_invoice' or bill.company_id != account.company_id
                    or bill.partner_id != account.partner_id or bill.currency_id.name != 'LKR'):
                raise ValidationError(_('Use an LKR vendor bill for the selected utility supplier and company.'))

    def action_post(self):
        for bill in self.filtered(lambda m: m.move_type == 'in_invoice'):
            if (bill.invoice_line_ids.purchase_line_id.product_id.filtered('sat_raw_material')
                    and bill.currency_id.name != 'LKR'):
                raise ValidationError(_('Raw material bills must use LKR.'))
        return super().action_post()


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    sat_vendor_request_key = fields.Char(copy=False, readonly=True)

    _sat_vendor_request_unique = models.Constraint(
        'UNIQUE(sat_vendor_request_key)',
        'This vendor payment request has already been recorded.')


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _sat_vendor_payment_values(self, values, batch_result):
        if values.get('partner_type') == 'supplier' and values.get('payment_type') == 'outbound':
            line_ids = sorted(batch_result['lines'].ids)
            key = f"{self.id}:{','.join(map(str, line_ids))}"
            if self.env['account.payment'].search_count([('sat_vendor_request_key', '=', key)]):
                raise ValidationError(_('This vendor payment request has already been recorded.'))
            values['sat_vendor_request_key'] = key
            bills = batch_result['lines'].move_id
            is_material_bill = bills.invoice_line_ids.purchase_line_id.product_id.filtered('sat_raw_material')
            if (bills.sat_utility_account_id or is_material_bill) and values.get('currency_id') != self.env.ref('base.LKR').id:
                raise ValidationError(_('Use LKR to pay utility and raw material bills.'))
        return values

    def _create_payment_vals_from_wizard(self, batch_result):
        return self._sat_vendor_payment_values(
            super()._create_payment_vals_from_wizard(batch_result), batch_result)

    def _create_payment_vals_from_batch(self, batch_result):
        return self._sat_vendor_payment_values(
            super()._create_payment_vals_from_batch(batch_result), batch_result)
