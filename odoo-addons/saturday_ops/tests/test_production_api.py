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
            'name': 'Synthetic paving stone', 'type': 'consu', 'is_storable': True,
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
        return response.json()['csrf']

    def entry(self, **changes):
        return dict({
            'requestKey': str(uuid4()), 'date': str(fields.Date.today()), 'productId': self.finished.id,
            'companyId': self.company.id, 'userId': self.current_user.id,
            'warehouseId': self.warehouse.id, 'employeeId': self.employee.id, 'produced': 1000,
            'rejected': 25, 'damaged': 0, 'materials': {str(self.bom.bom_line_ids.id): 1010},
        }, **changes)

    def record(self, csrf, data):
        return self.url_open('/sat/api/production/record', data={'csrf_token': csrf, 'payload': json.dumps(data)})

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
        self.assertEqual(batch['saleable'], 0)
        self.assertEqual(batch['materials'][0]['quantity'], 1010)
        self.assertEqual(self.available(self.finished, self.hold), 975)
        self.assertEqual(self.available(self.finished, self.warehouse.lot_stock_id), 0)
        self.assertEqual(self.available(self.raw, self.warehouse.lot_stock_id), 990)
        retry = self.record(csrf, data)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()['id'], batch['id'])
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
        self.assertEqual(self.env['stock.scrap'].search_count([('origin', '=', mo.name), ('state', '=', 'done')]), 1)
        self.assertEqual(mo.sat_release_move_id.state, 'done')
        history = self.url_open('/sat/api/production/history').json()
        self.assertEqual(history['rows'][0]['id'], mo.id)

    def test_insufficient_material_rolls_back_and_retry(self):
        csrf = self.login(self.worker)
        data = self.entry(materials={str(self.bom.bom_line_ids.id): 3000})
        response = self.record(csrf, data)
        self.assertEqual(response.status_code, 400, response.text)
        self.env.invalidate_all()
        self.assertFalse(self.env['mrp.production'].search([('sat_production_key', '=', data['requestKey'])]))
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
