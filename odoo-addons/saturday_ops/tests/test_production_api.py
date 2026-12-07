import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import requests

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged('-at_install', 'post_install')
class TestProductionApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.warehouse = env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.hold = env['stock.location'].create({
            'name': 'Synthetic curing', 'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id, 'company_id': cls.company.id,
        })
        cls.warehouse.sat_production_hold_id = cls.hold
        cls.worker = new_test_user(env, login='sat_mfg_worker', groups='base.group_user,mrp.group_mrp_user',
                                   company_id=cls.company.id)
        cls.manager = new_test_user(env, login='sat_mfg_manager', groups='base.group_user,mrp.group_mrp_manager',
                                    company_id=cls.company.id)
        cls.stock_user = new_test_user(env, login='sat_mfg_stock', groups='base.group_user,stock.group_stock_user',
                                       company_id=cls.company.id)
        cls.employee = env['hr.employee'].create({'name': 'Synthetic production worker', 'company_id': cls.company.id})
        cls.finished = env['product.product'].create({
            'name': 'Synthetic paving stone', 'type': 'consu', 'is_storable': True, 'tracking': 'lot',
            'sale_ok': True, 'company_id': cls.company.id,
        })
        cls.raw = env['product.product'].create({
            'name': 'Synthetic cement', 'type': 'consu', 'is_storable': True,
            'company_id': cls.company.id,
        })
        cls.bom = env['mrp.bom'].create({
            'product_tmpl_id': cls.finished.product_tmpl_id.id, 'product_id': cls.finished.id,
            'product_qty': 1, 'product_uom_id': cls.finished.uom_id.id, 'consumption': 'flexible',
            'company_id': cls.company.id, 'bom_line_ids': [Command.create({
                'product_id': cls.raw.id, 'product_qty': 1, 'product_uom_id': cls.raw.uom_id.id,
            })],
        })
        env['stock.quant']._update_available_quantity(cls.raw, cls.warehouse.lot_stock_id, 2000)

    def login(self, user):
        self.authenticate(user.login, user.login)
        response = self.url_open('/sat/api/production/options')
        self.assertEqual(response.status_code, 200, response.text)
        self.current_user = user
        self.scope = response.json()['scope']
        return response.json()['csrf']

    def entry(self, **changes):
        return dict({
            'requestKey': str(uuid4()), 'date': str(fields.Date.today()), 'productId': self.finished.id,
            'companyId': self.company.id, 'userId': self.current_user.id,
            'warehouseId': self.warehouse.id, 'employeeId': self.employee.id, 'produced': 1000,
            'rejected': 25, 'damaged': 0, 'materials': {str(self.bom.bom_line_ids.id): 1010},
        }, **changes)

    def record(self, csrf, data):
        return self.url_open('/sat/api/production/record', data={'csrf_token': csrf, 'payload': json.dumps(data), 'scope': self.scope})

    def release(self, csrf, batch_id, rejected=0, damaged=0):
        return self.url_open('/sat/api/production/release', data={
            'csrf_token': csrf, 'batch_id': str(batch_id),
            'additional_rejected': str(rejected), 'additional_damaged': str(damaged),
        })

    def available(self, product, location):
        self.env.invalidate_all()
        return product.with_context(location=location.id).free_qty

    def test_mfg_01_hold_scrap_release_and_retry(self):
        csrf = self.login(self.worker)
        data = self.entry()
        response = self.url_open('/sat/api/production/materials', params={
            'product_id': self.finished.id, 'warehouse_id': self.warehouse.id, 'produced': 1000})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['rows'][0]['expected'], 1000)
        response = self.record(csrf, data)
        self.assertEqual(response.status_code, 200, response.text)
        batch = response.json()
        self.assertEqual((batch['requestKey'], batch['scope'], batch['recorded']),
                         (data['requestKey'], self.scope, True))
        self.assertEqual(batch['saleable'], 0)
        self.assertEqual(batch['materials'][0]['quantity'], 1010)
        self.assertEqual(self.available(self.finished, self.hold), 975)
        self.assertEqual(self.available(self.finished, self.warehouse.lot_stock_id), 0)
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 990)
        retry = self.record(csrf, data)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()['id'], batch['id'])
        self.assertEqual(retry.json()['requestKey'], data['requestKey'])
        self.assertEqual(retry.json()['scope'], self.scope)
        self.assertEqual(self.record(csrf, dict(data, rejected=26)).status_code, 409)
        self.assertEqual(self.release(csrf, batch['id']).status_code, 403)
        csrf = self.login(self.manager)
        response = self.release(csrf, batch['id'])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['saleable'], 975)
        self.assertEqual(self.release(csrf, batch['id']).json()['saleable'], 975)
        self.assertEqual(self.available(self.finished, self.hold), 0)
        self.assertEqual(self.available(self.finished, self.warehouse.lot_stock_id), 975)
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 990)
        mo = self.env['mrp.production'].browse(batch['id'])
        self.assertEqual(mo.state, 'done')
        self.assertTrue(mo.sat_batch_lot_id)
        self.assertEqual(mo.lot_producing_ids, mo.sat_batch_lot_id)
        self.assertEqual(mo.sat_release_move_id.move_line_ids.lot_id, mo.sat_batch_lot_id)
        self.assertEqual(batch['lot'], mo.sat_batch_lot_id.name)
        self.assertEqual(self.env['stock.scrap'].search_count([('origin', '=', mo.name), ('state', '=', 'done')]), 1)
        self.assertEqual(mo.sat_release_move_id.state, 'done')
        history = self.url_open('/sat/api/production/history').json()
        self.assertEqual(history['rows'][0]['id'], mo.id)

    def test_insufficient_material_rolls_back_and_retry(self):
        csrf = self.login(self.worker)
        data = self.entry(materials={str(self.bom.bom_line_ids.id): 3000})
        response = self.record(csrf, data)
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual((response.json()['recorded'], response.json()['requestKey'], response.json()['scope']),
                         (False, data['requestKey'], self.scope))
        self.env.invalidate_all()
        self.assertFalse(self.env['mrp.production'].search([('sat_production_key', '=', data['requestKey'])]))
        self.assertFalse(self.env['stock.lot'].search([('product_id', '=', self.finished.id)]))
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 2000)
        self.assertEqual(self.available(self.finished, self.hold), 0)
        data['materials'] = {str(self.bom.bom_line_ids.id): 1000}
        response = self.record(csrf, data)
        self.assertEqual(response.status_code, 200, response.text)

    def test_reject_invalid_and_unprivileged(self):
        csrf = self.login(self.worker)
        self.assertEqual(self.record(csrf, self.entry(rejected=1001)).status_code, 400)
        self.assertEqual(self.record(csrf, self.entry(produced=1.5)).status_code, 400)
        self.assertEqual(self.record(csrf, self.entry(materials={})).status_code, 400)
        self.assertEqual(self.record(csrf, self.entry(employeeId=2147483647)).status_code, 404)
        self.assertEqual(self.record(csrf, self.entry(companyId=2147483647)).status_code, 409)
        self.authenticate(self.stock_user.login, self.stock_user.login)
        self.assertEqual(self.url_open('/sat/api/production/options').status_code, 403)

    def test_additional_quality_damage_and_retry(self):
        csrf = self.login(self.worker)
        response = self.record(csrf, self.entry(produced=100, rejected=2, damaged=3,
                                               materials={str(self.bom.bom_line_ids.id): 100}))
        self.assertEqual(response.status_code, 200, response.text)
        batch = response.json()
        self.assertEqual(self.available(self.finished, self.hold), 95)
        csrf = self.login(self.manager)
        self.assertEqual(self.release(csrf, batch['id'], damaged=96).status_code, 400)
        self.assertEqual(self.available(self.finished, self.hold), 95)
        response = self.release(csrf, batch['id'], rejected=4, damaged=1)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['saleable'], 90)
        self.assertEqual(response.json()['rejected'], 6)
        self.assertEqual(response.json()['damaged'], 4)
        self.assertEqual(self.release(csrf, batch['id'], rejected=4, damaged=1).status_code, 200)
        self.assertEqual(self.release(csrf, batch['id']).status_code, 409)
        self.assertEqual(self.available(self.finished, self.warehouse.lot_stock_id), 90)
        self.assertEqual(self.available(self.finished, self.hold), 0)

    def test_material_issue_return_native_movements(self):
        self.raw.write({'purchase_ok': True, 'sat_raw_material': True})
        stage = self.env['stock.location'].create({
            'name': 'Synthetic material staging', 'usage': 'internal',
            'location_id': self.warehouse.lot_stock_id.id, 'company_id': self.company.id,
        })
        self.warehouse.sat_material_stage_id = stage
        csrf = self.login(self.worker)
        data = {'kind': 'material-transfer', 'requestKey': str(uuid4()), 'companyId': self.company.id,
                'userId': self.worker.id, 'warehouseId': self.warehouse.id, 'productId': self.raw.id,
                'employeeId': self.employee.id, 'direction': 'issue', 'quantity': 150}
        def transfer(values):
            return self.url_open('/sat/api/production/material-transfer', data={
                'csrf_token': csrf, 'scope': self.scope, 'payload': json.dumps(values)})
        first = transfer(data)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(transfer(data).json()['id'], first.json()['id'])
        self.assertEqual(transfer(dict(data, quantity=151)).status_code, 409)
        returned = dict(data, requestKey=str(uuid4()), direction='return', quantity=40)
        self.assertEqual(transfer(dict(returned, quantity=151)).status_code, 400)
        self.assertEqual(transfer(returned).status_code, 200)
        self.assertEqual(transfer(returned).status_code, 200)
        self.env.invalidate_all()
        q = self.env['stock.quant']
        self.assertEqual(q._get_available_quantity(self.raw, stage, strict=True), 110)
        self.assertEqual(q._get_available_quantity(self.raw, self.warehouse.lot_stock_id, strict=True), 1890)
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 2000)
        moves = self.env['stock.move'].search([('sat_material_key', 'in', [data['requestKey'], returned['requestKey']])])
        self.assertEqual(len(moves), 2)
        self.assertTrue(all(m.state == 'done' for m in moves))
        self.assertEqual(moves.filtered(lambda m: m.sat_material_direction == 'return').location_id, stage)
        self.assertEqual(moves.filtered(lambda m: m.sat_material_direction == 'issue').location_dest_id, stage)
        history = self.url_open('/sat/api/production/material-transfers', params={'warehouse_id': self.warehouse.id}).json()
        self.assertEqual(len(history['rows']), 2)
        self.assertEqual(history['materials'][0]['staged'], 110)
        self.assertEqual(history['materials'][0]['stock'], 1890)
        with self.assertRaises(AccessError):
            moves.write({'sat_material_key': str(uuid4())})
        self.authenticate(self.stock_user.login, self.stock_user.login)
        self.assertEqual(self.url_open('/sat/api/production/material-transfers',
                                       params={'warehouse_id': self.warehouse.id}).status_code, 403)

    def test_post_release_damage_native_lot_and_replay(self):
        csrf = self.login(self.worker)
        batch = self.record(csrf, self.entry(produced=100, rejected=5, damaged=0,
                           materials={str(self.bom.bom_line_ids.id): 100})).json()
        data = {'kind': 'damage', 'requestKey': str(uuid4()), 'companyId': self.company.id,
                'userId': self.worker.id, 'batchId': batch['id'], 'quantity': 10}
        def damage(csrf, values):
            return self.url_open('/sat/api/production/damage', data={
                'csrf_token': csrf, 'payload': json.dumps(values), 'scope': self.scope})
        self.assertEqual(damage(csrf, data).status_code, 403)
        csrf = self.login(self.manager)
        data['userId'] = self.manager.id
        self.assertEqual(damage(csrf, data).status_code, 400)
        self.assertEqual(self.release(csrf, batch['id']).status_code, 200)
        self.assertEqual(damage(csrf, dict(data, quantity=96)).status_code, 400)
        result = damage(csrf, data)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['damaged'], 10)
        self.assertEqual(result.json()['saleable'], 85)
        self.assertEqual(damage(csrf, data).json()['damaged'], 10)
        self.assertEqual(damage(csrf, dict(data, quantity=11)).status_code, 409)
        self.env.invalidate_all()
        mo = self.env['mrp.production'].browse(batch['id'])
        scrap = self.env['stock.scrap'].search([('sat_damage_key', '=', data['requestKey'])])
        self.assertEqual(len(scrap), 1)
        self.assertEqual(scrap.lot_id, mo.sat_batch_lot_id)
        self.assertEqual(scrap.sat_damage_batch_id, mo)
        self.assertEqual(self.lot_available(mo.sat_batch_lot_id, self.warehouse.lot_stock_id), 85)
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 1900)
        self.assertEqual(self.url_open('/sat/api/production/history?day=' + str(mo.sat_production_date)).json()['count'], 1)
        self.assertEqual(self.url_open('/sat/api/production/history?day=2000-01-01').json()['count'], 0)
        self.assertEqual(self.url_open('/sat/api/production/history?day=invalid').status_code, 400)
        with self.assertRaises(AccessError):
            scrap.write({'sat_damage_key': 'forged'})

    def test_damage_in_child_location_and_package(self):
        csrf = self.login(self.worker)
        batch = self.record(csrf, self.entry(produced=100, rejected=0, damaged=0,
                           materials={str(self.bom.bom_line_ids.id): 100})).json()
        csrf = self.login(self.manager)
        self.assertEqual(self.release(csrf, batch['id']).status_code, 200)
        self.env.invalidate_all()
        mo = self.env['mrp.production'].browse(batch['id'])
        product, lot = mo.product_id, mo.sat_batch_lot_id
        root = self.warehouse.lot_stock_id
        child = self.env['stock.location'].create({'name': 'Synthetic stock bin', 'usage': 'internal',
                                                  'location_id': root.id, 'company_id': self.company.id})
        package = self.env['stock.package'].create({'name': 'Synthetic pack'})
        move = self.env['stock.move'].create({'company_id': self.company.id, 'product_id': product.id,
            'product_uom': product.uom_id.id, 'product_uom_qty': 20, 'location_id': root.id,
            'location_dest_id': child.id})
        move._action_confirm(merge=False)
        move._action_assign()
        self.assertEqual(move.quantity, 20)
        self.assertEqual(move.move_line_ids.lot_id, lot)
        move.move_line_ids.result_package_id = package
        move.picked = True
        move._action_done(cancel_backorder=True)
        path = '/sat/api/production/damage-locations/' + str(mo.id)
        options = self.url_open(path).json()['rows']
        self.assertTrue(any(r['locationId'] == child.id and r['packageId'] == package.id and r['available'] == 20 for r in options))
        data = {'kind': 'damage', 'requestKey': str(uuid4()), 'companyId': self.company.id,
                'userId': self.manager.id, 'batchId': mo.id, 'quantity': 5,
                'locationId': child.id, 'packageId': package.id}
        def damage(values):
            return self.url_open('/sat/api/production/damage', data={
                'csrf_token': csrf, 'scope': self.scope, 'payload': json.dumps(values)})
        self.assertEqual(damage(dict(data, packageId=0)).status_code, 400)
        self.assertEqual(damage(dict(data, locationId=mo.location_dest_id.id)).status_code, 400)
        result = damage(data)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(damage(data).json()['damaged'], 5)
        self.env.invalidate_all()
        q = self.env['stock.quant']
        self.assertEqual(q._get_available_quantity(product, child, lot_id=lot, package_id=package, strict=True), 15)
        self.assertEqual(q._get_available_quantity(product, root, lot_id=lot, strict=True), 80)
        scrap = self.env['stock.scrap'].search([('sat_damage_key', '=', data['requestKey'])])
        self.assertEqual(len(scrap), 1)
        self.assertEqual(scrap.lot_id, lot)
        self.assertEqual(scrap.package_id, package)
        self.assertEqual(scrap.location_id, child)

    def test_concurrent_http_replays(self):
        csrf = self.login(self.worker)
        data = self.entry()
        responses = self.concurrent_posts('/sat/api/production/record', {
            'csrf_token': csrf, 'payload': json.dumps(data),
        })
        for response in responses:
            self.assertIn(response.status_code, (200, 409), response.text)
        replay = self.record(csrf, data)
        self.assertEqual(replay.status_code, 200, replay.text)
        batch = replay.json()
        for response in responses:
            if response.status_code == 200:
                self.assertEqual(response.json()['id'], batch['id'])
        self.env.invalidate_all()
        self.assertEqual(self.env['mrp.production'].search_count([
            ('company_id', '=', self.company.id), ('sat_production_key', '=', data['requestKey']),
        ]), 1)
        self.assertEqual(self.available(self.finished, self.hold), 975)
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 990)
        csrf = self.login(self.manager)
        responses = self.concurrent_posts('/sat/api/production/release', {
            'csrf_token': csrf, 'batch_id': str(batch['id']),
        })
        for response in responses:
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['saleable'], 975)
        self.assertEqual(self.available(self.finished, self.hold), 0)
        self.assertEqual(self.available(self.finished, self.warehouse.lot_stock_id), 975)

    def concurrent_posts(self, path, data):
        # HttpCase shares the registry test transaction. This covers simultaneous
        # HTTP submissions, not races between independent committed DB transactions.
        self.cr.flush()
        self.cr.clear()
        with self.allow_requests():
            cookies = self.opener.cookies.get_dict()
            barrier = Barrier(2)
            url = self.base_url() + path

            def send():
                barrier.wait(timeout=10)
                return requests.post(url, data=data, cookies=cookies, timeout=30)

            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(send) for _ in range(2)]
                return [future.result(timeout=35) for future in futures]

    def test_company_isolation_csrf_and_protected_metadata(self):
        other = self.env['res.company'].create({'name': 'Synthetic other production company'})
        foreign_product = self.env['product.product'].create({
            'name': 'Synthetic foreign paving stone', 'type': 'consu', 'is_storable': True,
            'sale_ok': True, 'company_id': other.id,
        })
        foreign_manager = new_test_user(
            self.env, login='sat_mfg_foreign', groups='base.group_user,mrp.group_mrp_manager',
            company_id=other.id, company_ids=[Command.set(other.ids)],
        )
        csrf = self.login(self.worker)
        data = self.entry()
        no_csrf = self.url_open('/sat/api/production/record', data={'payload': json.dumps(data)})
        self.assertEqual(no_csrf.status_code, 400, no_csrf.text)
        self.assertEqual(self.record(csrf, dict(data, productId=foreign_product.id)).status_code, 404)
        response = self.record(csrf, data)
        self.assertEqual(response.status_code, 200, response.text)
        batch_id = response.json()['id']
        self.env.invalidate_all()
        mo = self.env['mrp.production'].browse(batch_id)
        with self.assertRaises(AccessError):
            mo.with_user(self.worker).write({'sat_release_at': fields.Datetime.now()})
        with self.assertRaises(AccessError):
            mo.with_user(self.worker).write({'sat_production_key': str(uuid4())})
        csrf = self.login(foreign_manager)
        self.assertEqual(self.release(csrf, batch_id).status_code, 404)
        response = self.url_open('/sat/api/production/history')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['count'], 0)

    def test_same_variant_batch_shortage_never_borrows_other_lot(self):
        csrf = self.login(self.worker)
        data = self.entry(produced=100, rejected=0, damaged=0,
                          materials={str(self.bom.bom_line_ids.id): 100})
        response = self.record(csrf, data)
        self.assertEqual(response.status_code, 200, response.text)
        first = response.json()
        response = self.record(csrf, dict(data, requestKey=str(uuid4())))
        self.assertEqual(response.status_code, 200, response.text)
        second = response.json()
        self.env.invalidate_all()
        a, b = self.env['mrp.production'].browse([first['id'], second['id']])
        self.assertNotEqual(a.sat_batch_lot_id, b.sat_batch_lot_id)

        # A native stock loss in A must not be made good by B's curing stock.
        loss = self.env['stock.scrap'].create({
            'product_id': self.finished.id, 'company_id': self.company.id,
            'product_uom_id': self.finished.uom_id.id, 'scrap_qty': 30,
            'location_id': self.hold.id, 'lot_id': a.sat_batch_lot_id.id,
        })
        loss.action_validate()
        self.assertEqual(loss.state, 'done')
        csrf = self.login(self.manager)
        self.assertEqual(self.release(csrf, a.id).status_code, 400)
        self.assertEqual(self.release(csrf, a.id, rejected=20).status_code, 400)
        self.assertEqual(self.release(csrf, a.id, rejected=100).status_code, 400)
        self.env.invalidate_all()
        self.assertFalse(a.sat_release_at)
        self.assertFalse(a.sat_release_move_id)
        self.assertEqual(a.sat_rejected, 0)
        self.assertEqual(self.available(self.finished, self.warehouse.lot_stock_id), 0)
        self.assertEqual(self.lot_available(a.sat_batch_lot_id, self.hold), 70)
        self.assertEqual(self.lot_available(b.sat_batch_lot_id, self.hold), 100)
        response = self.release(csrf, b.id, damaged=10)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['saleable'], 90)
        self.assertEqual(self.release(csrf, b.id, damaged=10).status_code, 200)
        self.assertEqual(self.lot_available(a.sat_batch_lot_id, self.hold), 70)
        self.assertEqual(self.lot_available(b.sat_batch_lot_id, self.hold), 0)
        self.assertEqual(self.lot_available(a.sat_batch_lot_id, self.warehouse.lot_stock_id), 0)
        self.assertEqual(self.lot_available(b.sat_batch_lot_id, self.warehouse.lot_stock_id), 90)
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 1800)

    def lot_available(self, lot, location):
        self.env.invalidate_all()
        return self.env['stock.quant']._get_available_quantity(
            self.finished, location, lot_id=lot, strict=True)

    def test_native_rpc_defaults_cannot_forge_production_metadata(self):
        csrf = self.login(self.worker)
        data = self.entry()
        fake_lot = self.env['stock.lot'].create({
            'name': 'Synthetic spoof lot', 'product_id': self.finished.id, 'company_id': self.company.id,
        })
        fake = {
            'sat_production_key': data['requestKey'], 'sat_production_hash': 'forged',
            'sat_production_date': str(fields.Date.today()), 'sat_employee_id': self.employee.id,
            'sat_warehouse_id': self.warehouse.id, 'sat_rejected': 25, 'sat_damaged': 2,
            'sat_release_rejected': 3, 'sat_release_damaged': 4,
            'sat_release_at': '2026-01-01 00:00:00', 'sat_release_user_id': self.manager.id,
            'sat_batch_lot_id': fake_lot.id,
        }
        for name, value in fake.items():
            self.env['ir.default'].set('mrp.production', name, value, user_id=self.worker.id)
        native_vals = {
            'product_id': self.finished.id, 'product_qty': 1, 'bom_id': self.bom.id,
            'company_id': self.company.id, 'picking_type_id': self.warehouse.manu_type_id.id,
        }
        for defaults in ({'default_' + k: v for k, v in fake.items()}, {}):
            response = self.url_open('/web/dataset/call_kw/mrp.production/create', json=self.build_rpc_payload({
                'model': 'mrp.production', 'method': 'create', 'args': [native_vals],
                'kwargs': {'context': defaults},
            }))
            result = response.json()
            self.assertNotIn('error', result, result)
            self.env.invalidate_all()
            mo = self.env['mrp.production'].browse(result['result'])
            for name in fake:
                self.assertFalse(mo[name], name)
        self.assertEqual(self.url_open('/sat/api/production/history').json()['count'], 0)
        response = self.record(csrf, data)
        self.assertEqual(response.status_code, 200, response.text)
        self.env.invalidate_all()
        mo = self.env['mrp.production'].browse(response.json()['id'])
        self.assertFalse(mo.sat_release_at)
        self.assertFalse(mo.sat_release_user_id)
        self.assertEqual(mo.sat_release_rejected, 0)
        self.assertEqual(mo.sat_release_damaged, 0)
        self.assertNotEqual(mo.sat_batch_lot_id, fake_lot)
        with self.assertRaises(AccessError):
            mo.with_user(self.worker).write({'sat_batch_lot_id': fake_lot.id})
        self.assertEqual(self.url_open('/sat/api/production/history').json()['count'], 1)
