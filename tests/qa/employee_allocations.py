import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from psycopg2.errors import SerializationFailure, UniqueViolation

from odoo import api
from odoo.addons.saturday_ops.models.employee_wages import EmployeeAdvance, EmployeeSettlement, EmployeeWage
from odoo.exceptions import ValidationError
if os.environ.get('SAT_QA_DISPOSABLE') != '1' or env.cr.dbname != 'saturday':
    raise RuntimeError('Disposable QA database required')

# Run after installation, outside the registry's module-loading lock.
shell_registry = env.registry
shell_company_id = env.company.id
env.cr.rollback()


class TestEmployeeAllocations(unittest.TestCase):
    def test_independent_committed_allocations(self):
        # HttpCase test cursors share a transaction. Use real, independent registry
        # cursors here and explicitly remove only the committed synthetic fixtures.
        registry = shell_registry
        company_id = shell_company_id
        context = {'allowed_company_ids': [company_id]}
        prefix = 'SAT-' + uuid4().hex

        def environment(cr):
            cr.execute("SET LOCAL lock_timeout = '10s'")
            cr.execute("SET LOCAL statement_timeout = '20s'")
            return api.Environment(cr, api.SUPERUSER_ID, context)

        with registry.cursor() as cr:
            env = environment(cr)
            employee = env['hr.employee'].create({'name': prefix, 'company_id': company_id})
            employee_id = employee.id
            wages = env['sat.employee.wage'].create([
                {'employee_id': employee_id, 'day': f'2024-01-0{n}', 'base_cents': 10000}
                for n in range(1, 6)
            ])
            wage_ids = wages.ids
            advance_id = env['sat.employee.advance'].create({
                'employee_id': employee_id, 'day': '2024-01-01',
                'reference': prefix + '-ADV', 'amount_cents': 10000,
            }).id
            cr.commit()

        def cleanup():
            with registry.cursor() as cr:
                env = environment(cr)
                # Bypass only our immutable-record overrides for isolated synthetic
                # test teardown. Production code has no such deletion path.
                settlements = env['sat.employee.settlement'].search([('employee_id', '=', employee_id)])
                super(EmployeeSettlement, settlements).unlink()
                super(EmployeeAdvance, env['sat.employee.advance'].browse(advance_id)).unlink()
                super(EmployeeWage, env['sat.employee.wage'].browse(wage_ids)).unlink()
                env['hr.employee'].browse(employee_id).unlink()
                cr.commit()

        self.addCleanup(cleanup)

        def race(left, right):
            barrier = Barrier(2, timeout=15)

            def worker(values):
                try:
                    with registry.cursor() as cr:
                        cr.execute("SET LOCAL statement_timeout = '15s'")
                        env = environment(cr)
                        # Establish repeatable-read snapshots before either writer mutates.
                        env['sat.employee.wage'].browse(values['wage_id']).read(['revision'])
                        if values.get('advance_id'):
                            env['sat.employee.advance'].browse(values['advance_id']).read(['revision'])
                        barrier.wait()
                        env['sat.employee.settlement'].create(values)
                        cr.commit()
                    return 'committed'
                except (SerializationFailure, UniqueViolation, ValidationError) as exc:
                    return type(exc).__name__

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(worker, left)
                second = pool.submit(worker, right)
                outcomes = [first.result(timeout=40), second.result(timeout=40)]
            self.assertEqual(outcomes.count('committed'), 1, outcomes)
            return right if outcomes[0] == 'committed' else left

        def values(wage, suffix, **amounts):
            return {'wage_id': wage, 'day': '2024-01-10', 'reference': prefix + suffix, **amounts}

        loser = race(values(wage_ids[0], '-P1', paid_cents=7000),
                     values(wage_ids[0], '-P2', paid_cents=7000))
        with registry.cursor() as cr:
            env = environment(cr)
            wage = env['sat.employee.wage'].browse(wage_ids[0])
            self.assertEqual((wage.paid_cents, wage.outstanding_cents), (7000, 3000))
            with self.assertRaises(ValidationError), cr.savepoint():
                env['sat.employee.settlement'].create(loser)
            self.assertEqual(wage.outstanding_cents, 3000)

        loser = race(values(wage_ids[1], '-D1', advance_id=advance_id, deduction_cents=7000),
                     values(wage_ids[2], '-D2', advance_id=advance_id, deduction_cents=7000))
        with registry.cursor() as cr:
            env = environment(cr)
            advance = env['sat.employee.advance'].browse(advance_id)
            self.assertEqual(advance.remaining_cents, 3000)
            with self.assertRaises(ValidationError), cr.savepoint():
                env['sat.employee.settlement'].create(loser)
            self.assertEqual(advance.remaining_cents, 3000)

        duplicate = values(wage_ids[3], '-SAME', paid_cents=1000)
        race(duplicate, values(wage_ids[4], '-SAME', paid_cents=1000))
        with registry.cursor() as cr:
            env = environment(cr)
            records = env['sat.employee.settlement'].search([('employee_id', '=', employee_id)])
            self.assertEqual(len(records), 3)
            self.assertEqual(len(records.filtered(lambda record: record.reference == duplicate['reference'].upper())), 1)
            self.assertEqual(sum(records.mapped('paid_cents')), 8000)
            self.assertEqual(sum(records.mapped('deduction_cents')), 7000)
            self.assertEqual(sum(env['sat.employee.wage'].browse(wage_ids).mapped('outstanding_cents')), 35000)


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestEmployeeAllocations))
if not result.wasSuccessful() or result.testsRun != 1:
    raise SystemExit(1)
print('Independent committed employee allocations passed')
