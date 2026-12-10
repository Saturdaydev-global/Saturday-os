from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestStockApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search([
            ('company_id', '=', cls.company.id)], limit=1)
        cls.stock_user = new_test_user(
            cls.env, login='sat_stock_test', groups='base.group_user,stock.group_stock_user',
            company_id=cls.company.id)
        cls.other_user = new_test_user(
            cls.env, login='sat_other_test', groups='base.group_user', company_id=cls.company.id)
        size = cls.env['product.attribute'].create({'name': 'Test size', 'create_variant': 'always'})
        colour = cls.env['product.attribute'].create({'name': 'Test colour', 'create_variant': 'always'})
        vals = cls.env['product.attribute.value']
        cls.small, cls.large = vals.create([
            {'name': '4×4', 'attribute_id': size.id}, {'name': '4×8', 'attribute_id': size.id}])
        cls.red, cls.black = vals.create([
            {'name': 'Red', 'attribute_id': colour.id}, {'name': 'Black', 'attribute_id': colour.id}])
        cls.template = cls.env['product.template'].create({
            'name': 'Synthetic interlock', 'type': 'consu', 'is_storable': True,
            'sale_ok': True, 'company_id': cls.company.id,
            'attribute_line_ids': [
                Command.create({'attribute_id': size.id, 'value_ids': [Command.set((cls.small | cls.large).ids)]}),
                Command.create({'attribute_id': colour.id, 'value_ids': [Command.set((cls.red | cls.black).ids)]}),
            ],
        })
        cls.variant = cls.template.product_variant_ids.filtered(
            lambda p: set(p.product_template_attribute_value_ids.product_attribute_value_id.ids)
            == {cls.small.id, cls.red.id})
        assert len(cls.variant) == 1
        cls.env['stock.quant']._update_available_quantity(cls.variant, cls.warehouse.lot_stock_id, 100)
        cls.env['stock.quant']._update_reserved_quantity(cls.variant, cls.warehouse.lot_stock_id, 25)

    def stock_response(self, values):
        return self.url_open('/sat/api/stock', params={
            'template_id': self.template.id, 'warehouse_id': self.warehouse.id,
            'values': ','.join(str(v.id) for v in values),
        })

    def test_filter_and_native_free_stock(self):
        self.authenticate(self.stock_user.login, self.stock_user.login)
        response = self.stock_response([self.small, self.red])
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['count'], 1)
        row = data['rows'][0]
        self.assertEqual(row['id'], self.variant.id)
        self.assertEqual(row['onHand'], 100)
        self.assertEqual(row['reserved'], 25)
        self.assertEqual(row['available'], 75)
        response = self.stock_response([self.large, self.red])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['rows'][0]['available'], 0)

    def test_invalid_filter(self):
        self.authenticate(self.stock_user.login, self.stock_user.login)
        self.assertEqual(self.stock_response([self.small, self.large]).status_code, 400)

    def test_no_inventory_permission(self):
        self.authenticate(self.other_user.login, self.other_user.login)
        self.assertEqual(self.stock_response([self.small]).status_code, 403)

    def test_dashboard_native_stock_and_route_permissions(self):
        raw = self.env['product.product'].create({
            'name': 'AA Synthetic raw material', 'type': 'consu', 'is_storable': True,
            'sat_raw_material': True, 'sale_ok': False, 'company_id': self.company.id,
        })
        self.env['stock.quant']._update_available_quantity(raw, self.warehouse.lot_stock_id, 8)
        self.env['stock.quant']._update_reserved_quantity(raw, self.warehouse.lot_stock_id, 2)
        foreign = self.env['res.company'].create({'name': 'Synthetic dashboard foreign company'})
        self.env['product.product'].with_company(foreign).create({
            'name': 'AA Foreign raw material', 'type': 'consu', 'is_storable': True,
            'sat_raw_material': True, 'sale_ok': False, 'company_id': foreign.id,
        })
        self.authenticate(self.stock_user.login, self.stock_user.login)
        response = self.url_open('/sat/api/dashboard')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn('no-store', response.headers['Cache-Control'])
        data = response.json()
        self.assertEqual(data['metrics'], {})
        self.assertEqual(data['materials']['warehouse'], self.warehouse.name)
        row = next(row for row in data['materials']['rows'] if row['id'] == raw.id)
        self.assertEqual(row['available'], 6)
        self.assertNotIn('AA Foreign raw material', [row['name'] for row in data['materials']['rows']])
        self.assertEqual(self.url_open('/sat/?view=dashboard').status_code, 200)
        self.assertEqual(self.url_open('/sat/?view=sales').status_code, 403)
        self.assertEqual(self.url_open('/sat/?production=1').status_code, 403)
        self.authenticate(self.other_user.login, self.other_user.login)
        self.assertEqual(self.url_open('/sat/api/dashboard').status_code, 403)
        self.assertEqual(self.url_open('/sat/?view=dashboard').status_code, 403)

    def test_updates_administrator_only(self):
        administrator = new_test_user(self.env, login='sat_updates_admin',
                                      groups='base.group_system', company_id=self.company.id)
        self.authenticate(self.stock_user.login, self.stock_user.login)
        self.assertFalse(self.url_open('/sat/api/navigation').json()['updates'])
        self.assertEqual(self.url_open('/sat/api/updates').status_code, 403)
        self.assertEqual(self.url_open('/sat/?view=updates').status_code, 403)
        self.authenticate(administrator.login, administrator.login)
        self.assertTrue(self.url_open('/sat/api/navigation').json()['updates'])
        response = self.url_open('/sat/api/updates')
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertIn('installed', response.json())
        self.assertEqual(self.url_open('/sat/?view=updates').status_code, 200)
