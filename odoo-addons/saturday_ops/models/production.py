from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    sat_production_hold_id = fields.Many2one(
        'stock.location', string='Production holding location', check_company=True,
        domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]")

    sat_material_stage_id = fields.Many2one(
        'stock.location', string='Material staging location', check_company=True,
        domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]")

    @api.constrains('sat_material_stage_id', 'lot_stock_id')
    def _check_sat_material_stage(self):
        for warehouse in self.filtered('sat_material_stage_id'):
            warehouse._sat_check_material_stage()

    def _sat_check_material_stage(self):
        self.ensure_one()
        stage = self.sat_material_stage_id
        if (not stage or stage.usage != 'internal' or stage.company_id != self.company_id
                or stage == self.lot_stock_id
                or stage.location_id != self.lot_stock_id or stage.scrap_location):
            raise ValidationError('Configure a dedicated internal material staging location directly under warehouse stock.')
        return stage

    @api.constrains('sat_production_hold_id', 'lot_stock_id')
    def _check_sat_production_hold(self):
        for warehouse in self.filtered('sat_production_hold_id'):
            warehouse._sat_check_hold(warehouse.sat_production_hold_id)

    def _sat_check_hold(self, hold):
        self.ensure_one()
        roots = self.search([('company_id', '=', self.company_id.id)]).lot_stock_id
        if not hold or hold.usage != 'internal' or hold.company_id != self.company_id:
            raise ValidationError('Configure an internal production holding location outside saleable stock.')
        # Also reject ancestors of saleable locations.
        if any(str(root.id) in hold.parent_path.split('/') or
               str(hold.id) in root.parent_path.split('/') for root in roots):
            raise ValidationError('Production holding must be outside every saleable stock subtree.')


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    sat_production_key = fields.Char(copy=False, index=True)
    sat_production_hash = fields.Char(copy=False)
    sat_production_date = fields.Date(copy=False, index=True)
    sat_employee_id = fields.Many2one('hr.employee', copy=False, check_company=True)
    sat_warehouse_id = fields.Many2one('stock.warehouse', copy=False, check_company=True)
    sat_rejected = fields.Integer(copy=False)
    sat_damaged = fields.Integer(copy=False)
    sat_release_rejected = fields.Integer(copy=False)
    sat_release_damaged = fields.Integer(copy=False)
    sat_release_at = fields.Datetime(copy=False)
    sat_release_user_id = fields.Many2one('res.users', copy=False)
    sat_release_move_id = fields.Many2one('stock.move', copy=False, check_company=True)
    sat_batch_lot_id = fields.Many2one('stock.lot', copy=False, check_company=True, ondelete='restrict', index=True)

    _sat_batch_lot_unique = models.Constraint('UNIQUE(sat_batch_lot_id)', 'A production lot belongs to one batch.')

    _sat_request_unique = models.Constraint(
        'UNIQUE(company_id, sat_production_key)', 'Production request already recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        if any(any(key.startswith('sat_') for key in vals) for vals in vals_list):
            raise AccessError('Use the production entry to record a batch.')
        # ORM defaults are applied after this override. Supply safe explicit
        # values so context defaults and ir.default cannot forge a batch.
        return super().create([dict(vals, **self._sat_empty_metadata()) for vals in vals_list])

    @api.model
    def _sat_empty_metadata(self):
        return {
            'sat_production_key': False, 'sat_production_hash': False,
            'sat_production_date': False, 'sat_employee_id': False,
            'sat_warehouse_id': False, 'sat_rejected': 0, 'sat_damaged': 0,
            'sat_release_rejected': 0, 'sat_release_damaged': 0,
            'sat_release_at': False, 'sat_release_user_id': False,
            'sat_release_move_id': False, 'sat_batch_lot_id': False,
        }

    def write(self, vals):
        if any(key.startswith('sat_') for key in vals):
            raise AccessError('Production batch metadata cannot be edited directly.')
        return super().write(vals)

    @api.model
    def _sat_create_batch(self, vals):
        if not self.env.user.has_group('mrp.group_mrp_user'):
            raise AccessError('Manufacturing permission is required.')
        return super().create([dict(self._sat_empty_metadata(), **vals)])

    def _sat_write_release(self, vals):
        if not self.env.user.has_group('mrp.group_mrp_manager'):
            raise AccessError('Manufacturing manager permission is required.')
        return super().write(vals)


class StockScrap(models.Model):
    _inherit = 'stock.scrap'

    sat_damage_key = fields.Char(copy=False, readonly=True, index=True)
    sat_damage_hash = fields.Char(copy=False, readonly=True)
    sat_damage_batch_id = fields.Many2one('mrp.production', copy=False, readonly=True,
                                         check_company=True, ondelete='restrict')
    _sat_damage_unique = models.Constraint('UNIQUE(company_id, sat_damage_key)',
                                           'This damage request has already been recorded.')

    @api.model_create_multi
    def create(self, vals_list):
        metadata = {'sat_damage_key': False, 'sat_damage_hash': False, 'sat_damage_batch_id': False}
        if any(metadata.keys() & vals.keys() for vals in vals_list):
            raise AccessError('Damage request metadata is managed by Saturday OS.')
        return super().create([dict(vals, **metadata) for vals in vals_list])

    def write(self, vals):
        if {'sat_damage_key', 'sat_damage_hash', 'sat_damage_batch_id'} & vals.keys():
            raise AccessError('Damage request metadata cannot be edited.')
        if any(scrap.sat_damage_key and scrap.state == 'done' for scrap in self) and {
            'company_id', 'product_id', 'product_uom_id', 'lot_id', 'location_id',
            'scrap_location_id', 'scrap_qty', 'state', 'origin', 'owner_id', 'package_id',
        } & vals.keys():
            raise AccessError('Recorded batch damage cannot be edited.')
        return super().write(vals)

    def do_scrap(self):
        if any(scrap.sat_damage_key and scrap.state == 'done' for scrap in self):
            raise ValidationError('This damage has already been recorded.')
        return super().do_scrap()

    @api.model
    def _sat_create_damage(self, vals):
        if not self.env.user.has_group('mrp.group_mrp_manager'):
            raise AccessError('Manufacturing manager permission is required.')
        return super().create([vals])


class StockMove(models.Model):
    _inherit = 'stock.move'

    sat_material_key = fields.Char(copy=False, readonly=True, index=True)
    sat_material_hash = fields.Char(copy=False, readonly=True)
    sat_material_direction = fields.Selection([('issue', 'Issue'), ('return', 'Return')], copy=False, readonly=True)
    sat_material_warehouse_id = fields.Many2one('stock.warehouse', copy=False, readonly=True, check_company=True)
    sat_material_employee_id = fields.Many2one('hr.employee.public', copy=False, readonly=True, check_company=True)

    _sat_material_unique = models.Constraint('UNIQUE(company_id, sat_material_key)', 'Material request already recorded.')

    @api.model
    def _sat_material_metadata(self):
        return dict.fromkeys(('sat_material_key', 'sat_material_hash', 'sat_material_direction',
                             'sat_material_warehouse_id', 'sat_material_employee_id'), False)

    @api.model_create_multi
    def create(self, vals_list):
        metadata = self._sat_material_metadata()
        if any(metadata.keys() & vals.keys() for vals in vals_list):
            raise AccessError('Record material transfers through the operator workflow.')
        return super().create([dict(vals, **metadata) for vals in vals_list])

    def write(self, vals):
        if self._sat_material_metadata().keys() & vals.keys():
            raise AccessError('Material transfer metadata cannot be edited.')
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _sat_keep_material_transfer(self):
        if self.filtered('sat_material_key'):
            raise ValidationError('Use a native return movement instead of deleting a recorded material transfer.')

    @api.model
    def _sat_create_material_transfer(self, vals):
        if not self.env.user.has_group('mrp.group_mrp_user'):
            raise AccessError('Manufacturing permission is required.')
        return super().create([dict(self._sat_material_metadata(), **vals)])
