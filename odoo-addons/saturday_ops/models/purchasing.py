from hashlib import sha256
import json
import math
import re

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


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

    sat_purchase_key = fields.Char(copy=False, readonly=True, index=True)
    sat_purchase_hash = fields.Char(copy=False, readonly=True)
    _sat_purchase_key_unique = models.Constraint('UNIQUE(company_id, sat_purchase_key)', 'Purchase request already recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        if any({'sat_purchase_key', 'sat_purchase_hash'} & vals.keys() for vals in vals_list):
            raise AccessError(_('Purchase request metadata is managed by Saturday OS.'))
        return super().create([dict(vals, sat_purchase_key=False, sat_purchase_hash=False) for vals in vals_list])

    def write(self, vals):
        if {'sat_purchase_key', 'sat_purchase_hash'} & vals.keys():
            raise AccessError(_('Purchase request metadata is immutable.'))
        if 'company_id' in vals and any(r.sat_purchase_key and r.company_id.id != vals['company_id'] for r in self):
            raise AccessError(_('A recorded purchase request cannot change company.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _sat_preserve_purchase_request(self):
        if self.filtered('sat_purchase_key'):
            raise UserError(_('Cancel a keyed record instead of deleting its request identity.'))

    def _sat_bind_purchase_request(self, key, fingerprint):
        self.ensure_one()
        self.check_access('write')
        if self.sat_purchase_key or not self.env.user.has_group('purchase.group_purchase_user'):
            raise AccessError(_('Purchasing permission is required; request metadata is immutable.'))
        return super().write({'sat_purchase_key': key, 'sat_purchase_hash': fingerprint})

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

    def _sat_requires_lkr(self):
        self.ensure_one()
        products = self.invoice_line_ids.product_id | self.invoice_line_ids.purchase_line_id.product_id
        return bool(self.sat_utility_account_id or products.filtered('sat_raw_material'))

    def _post(self, soft=True):
        for bill in self.filtered(lambda m: m.move_type == 'in_invoice'):
            if bill._sat_requires_lkr() and bill.currency_id != self.env.ref('base.LKR'):
                raise ValidationError(_('Utility and raw material bills must use LKR.'))
        return super()._post(soft=soft)


_VENDOR_INTENT_FIELDS = {'sat_vendor_request_key', 'sat_vendor_intent_ref', 'sat_vendor_intent_hash'}


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    sat_vendor_request_key = fields.Char(copy=False, readonly=True)
    sat_vendor_intent_ref = fields.Char(string='Payment voucher reference', copy=False, readonly=True)
    sat_vendor_intent_hash = fields.Char(copy=False, readonly=True)

    _sat_vendor_request_unique = models.Constraint(
        'UNIQUE(sat_vendor_request_key)',
        'This vendor payment request has already been recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        if any(_VENDOR_INTENT_FIELDS.intersection(vals) for vals in vals_list) or any(
                'default_' + name in self.env.context for name in _VENDOR_INTENT_FIELDS):
            raise AccessError(_('Register the vendor payment from its bill.'))
        return super().create([dict(vals, **dict.fromkeys(_VENDOR_INTENT_FIELDS, False))
                               for vals in vals_list])

    def write(self, vals):
        if _VENDOR_INTENT_FIELDS.intersection(vals):
            raise AccessError(_('Payment intent metadata cannot be edited.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _sat_preserve_vendor_intent(self):
        if self.filtered('sat_vendor_intent_hash'):
            raise UserError(_('Cancel or reverse a registered payment instead of deleting its reference.'))

    def _sat_bind_vendor_intent(self, key, reference, fingerprint):
        self.ensure_one()
        if self.sat_vendor_request_key or self.partner_type != 'supplier' or self.payment_type != 'outbound':
            raise ValidationError(_('Cannot bind this payment intent.'))
        return super().write({
            'sat_vendor_request_key': key,
            'sat_vendor_intent_ref': reference,
            'sat_vendor_intent_hash': fingerprint,
        })


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    sat_vendor_intent_ref = fields.Char(
        string='Payment voucher reference', copy=False,
        help='Use a unique cash voucher, bank transfer or cheque reference. Write it down before submitting. '
             'If the result is uncertain, reopen the bill and reuse exactly the same reference and payment details.')

    def _sat_vendor_bills(self):
        self.ensure_one()
        if self.partner_type != 'supplier' or self.payment_type != 'outbound':
            return self.env['account.move']
        return self.line_ids.move_id.filtered(lambda m: m.move_type == 'in_invoice')

    def _sat_vendor_intent(self, bill):
        self.ensure_one()
        reference = (self.sat_vendor_intent_ref or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9./_-]{0,79}', reference):
            raise ValidationError(_('Enter a unique payment voucher reference (1–80 letters, digits, dots, slashes, underscores or hyphens).'))
        if not self.currency_id or not math.isfinite(self.amount) or self.currency_id.compare_amounts(self.amount, 0) <= 0:
            raise ValidationError(_('Enter a positive payment amount.'))
        if not self.payment_date or not self.journal_id or not self.payment_method_line_id:
            raise ValidationError(_('Select the payment date, journal and method.'))
        payload = {
            'company': bill.company_id.id,
            'bill': bill.id,
            'partner': self.partner_id.id,
            'amount': self.currency_id.round(self.amount),
            'currency': self.currency_id.id,
            'date': str(self.payment_date),
            'journal': self.journal_id.id,
            'method': self.payment_method_line_id.id,
            'bank': self.partner_bank_id.id or 0,
            'memo': self.communication or '',
        }
        fingerprint = sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return f'v2:{bill.company_id.id}:{reference}', reference, fingerprint

    def _sat_validate_vendor_scope(self, bills):
        self.check_access('write')
        self.line_ids.check_access('read')
        bills.check_access('write')
        if not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(_('Invoicing access is required.'))
        if (len(bills) != 1 or self.line_ids.move_id != bills
                or bills.company_id != self.env.company or self.company_id != bills.company_id
                or not self.can_edit_wizard or not self.partner_id
                or self.partner_id.commercial_partner_id != bills.commercial_partner_id):
            raise ValidationError(_('Register one vendor bill at a time in the current company.'))
        if bills.state != 'posted':
            raise ValidationError(_('Register payment on a posted vendor bill.'))
        if bills._sat_requires_lkr() and (
                bills.currency_id != self.env.ref('base.LKR') or self.currency_id != self.env.ref('base.LKR')):
            raise ValidationError(_('Use LKR to pay utility and raw material bills.'))

    def _create_payments(self):
        self.ensure_one()
        bills = self._sat_vendor_bills()
        if not bills:
            return super()._create_payments()
        self._sat_validate_vendor_scope(bills)
        key, reference, fingerprint = self._sat_vendor_intent(bills)

        # Serialize native bill reconciliation and the residual check.
        bills.lock_for_update(allow_referencing=True)
        bills.invalidate_recordset(['amount_residual', 'state', 'payment_state'])
        self._sat_validate_vendor_scope(bills)
        existing = self.env['account.payment'].search([('sat_vendor_request_key', '=', key)], limit=1)
        if existing:
            existing.check_access('read')
            if existing.sat_vendor_intent_hash != fingerprint:
                raise ValidationError(_('This payment voucher reference belongs to different payment details.'))
            if existing.state not in ('paid', 'in_process'):
                raise ValidationError(_('This reference belongs to a canceled, rejected or unposted payment. Review it in Payments.'))
            return existing

        if bills.payment_state == 'blocked':
            raise ValidationError(_('This bill is blocked for payment.'))
        if self.currency_id != bills.currency_id:
            raise ValidationError(_('Use the bill currency for this payment.'))
        if self.currency_id.compare_amounts(self.amount, bills.amount_residual) > 0:
            raise ValidationError(_('Payment exceeds the outstanding bill balance.'))
        if (self.payment_difference_handling == 'reconcile'
                and self.currency_id.compare_amounts(self.amount, bills.amount_residual) != 0):
            raise ValidationError(_('Keep the unpaid balance open. Write-offs require a separate approved accounting correction.'))
        if not self.payment_method_line_id.payment_account_id:
            raise ValidationError(_('Configure the native payment method outstanding account before recording payment.'))
        return super()._create_payments()

    def _init_payments(self, to_process, edit_mode=False):
        bills = self._sat_vendor_bills()
        if not bills:
            return super()._init_payments(to_process, edit_mode=edit_mode)
        key, reference, fingerprint = self._sat_vendor_intent(bills)
        if len(to_process) != 1:
            raise ValidationError(_('Register one payment per voucher reference.'))
        values = to_process[0]['create_vals']
        if (to_process[0]['to_reconcile'].move_id != bills
                or values.get('company_id') != bills.company_id.id
                or values.get('partner_type') != 'supplier'
                or values.get('payment_type') != 'outbound'
                or values.get('currency_id') != self.currency_id.id
                or self.currency_id.compare_amounts(values.get('amount', 0), self.amount) != 0
                or values.get('write_off_line_vals')):
            raise ValidationError(_('Native payment details do not match this voucher. Review the bill and payment method.'))
        payments = super()._init_payments(to_process, edit_mode=edit_mode)
        payments._sat_bind_vendor_intent(key, reference, fingerprint)
        return payments


class ResPartner(models.Model):
    _inherit = 'res.partner'

    sat_supplier_key = fields.Char(copy=False, readonly=True, index=True)
    sat_supplier_hash = fields.Char(copy=False, readonly=True)
    _sat_supplier_key_unique = models.Constraint('UNIQUE(company_id, sat_supplier_key)', 'Supplier request already recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        if any({'sat_supplier_key', 'sat_supplier_hash'} & vals.keys() for vals in vals_list):
            raise AccessError(_('Supplier request metadata is managed by Saturday OS.'))
        return super().create([dict(vals, sat_supplier_key=False, sat_supplier_hash=False) for vals in vals_list])

    def write(self, vals):
        if {'sat_supplier_key', 'sat_supplier_hash'} & vals.keys():
            raise AccessError(_('Supplier request metadata is immutable.'))
        if 'company_id' in vals and any(r.sat_supplier_key and r.company_id.id != vals['company_id'] for r in self):
            raise AccessError(_('A recorded supplier cannot change company.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _sat_preserve_supplier_request(self):
        if self.filtered('sat_supplier_key'):
            raise UserError(_('Archive this supplier instead of deleting its request identity.'))

    def _sat_bind_supplier_request(self, key, fingerprint):
        self.ensure_one()
        self.check_access('write')
        if self.sat_supplier_key or not self.env.user.has_group('purchase.group_purchase_user'):
            raise AccessError(_('Purchasing permission is required; request metadata is immutable.'))
        return super().write({'sat_supplier_key': key, 'sat_supplier_hash': fingerprint})
