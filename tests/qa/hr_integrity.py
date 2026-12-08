"""Independent committed transactions, only in the disposable CI database."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from psycopg2.errors import SerializationFailure, UniqueViolation
from odoo import Command, api, fields
from odoo.exceptions import ValidationError
from odoo.tests.common import new_test_user

if os.environ.get('SAT_QA_DISPOSABLE') != '1' or env.cr.dbname != 'saturday':
    raise RuntimeError('Disposable QA database required')
registry = env.registry
env.cr.rollback()


class HRIntegrity(unittest.TestCase):
    def setUp(self):
        self.prefix = 'HRQA-' + uuid4().hex[:12]
        with registry.cursor() as cr:
            setup = api.Environment(cr, api.SUPERUSER_ID, {})
            currency = setup.ref('base.LKR')
            currency.active = True
            company = setup['res.company'].create({'name': self.prefix, 'currency_id': currency.id})
            self.company = company.id
            setup = setup(context={'allowed_company_ids': [self.company]})
            manager = new_test_user(setup, login=self.prefix + '-manager', company_id=self.company,
                groups='base.group_user,hr.group_hr_manager,hr_attendance.group_hr_attendance_user,account.group_account_manager,account.group_account_readonly')
            officer = new_test_user(setup, login=self.prefix + '-officer', company_id=self.company,
                groups='base.group_user,hr_attendance.group_hr_attendance_user')
            self.manager, self.officer = manager.id, officer.id
            employee = setup['hr.employee'].create({'name': self.prefix, 'company_id': self.company})
            self.employee = employee.id
            cr.commit()

    def environment(self, cr, user=None):
        cr.execute("SET LOCAL lock_timeout = '10s'")
        cr.execute("SET LOCAL statement_timeout = '25s'")
        return api.Environment(cr, user or self.manager, {'allowed_company_ids': [self.company]})

    def race(self, left, right, snapshot, users=None):
        barrier = Barrier(2, timeout=15)
        users = users or (self.manager, self.manager)

        def worker(action, user):
            try:
                with registry.cursor() as cr:
                    current = self.environment(cr, user)
                    snapshot(current)
                    barrier.wait()
                    action(current)
                    cr.commit()
                    return 'committed'
            except (SerializationFailure, UniqueViolation, ValidationError) as exc:
                return type(exc).__name__

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(worker, action, user) for action, user in zip((left, right), users)]
            outcomes = [job.result(timeout=45) for job in jobs]
        self.assertEqual(outcomes.count('committed'), 1, outcomes)
        return outcomes

    def test_archive_arrival_and_closed_overlap(self):
        def snapshot(current):
            current['hr.employee'].browse(self.employee).read(['active'])

        def arrival(current):
            current['hr.attendance'].create({'employee_id': self.employee, 'check_in': '2024-01-02 02:00:00'})

        def archive(current):
            current['hr.employee'].browse(self.employee).write({'active': False})

        outcomes = self.race(arrival, archive, snapshot, (self.officer, self.manager))
        with registry.cursor() as cr:
            current = self.environment(cr)
            employee = current['hr.employee'].browse(self.employee)
            records = current['hr.attendance'].search([('employee_id', '=', self.employee)])
            self.assertEqual((employee.active, len(records)), (True, 1) if outcomes[0] == 'committed' else (False, 0))
            if employee.active:
                with self.assertRaises(ValidationError), cr.savepoint():
                    archive(current)
                records.write({'check_out': '2024-01-02 10:00:00'})
                archive(current)
            with self.assertRaises(ValidationError), cr.savepoint():
                arrival(current)
            employee.active = True
            cr.commit()

        def closed(current, start, end):
            current['hr.attendance'].create({'employee_id': self.employee, 'check_in': start, 'check_out': end})

        self.race(lambda e: closed(e, '2024-01-03 02:00:00', '2024-01-03 06:00:00'),
                  lambda e: closed(e, '2024-01-03 04:00:00', '2024-01-03 08:00:00'), snapshot)
        with registry.cursor() as cr:
            current = self.environment(cr)
            self.assertEqual(current['hr.attendance'].search_count([
                ('employee_id', '=', self.employee), ('check_in', '>=', '2024-01-03 00:00:00')]), 1)

    def test_concurrent_attendance_corrections(self):
        with registry.cursor() as cr:
            current = self.environment(cr)
            records = current['hr.attendance'].create([
                {'employee_id': self.employee, 'check_in': '2024-01-04 02:00:00', 'check_out': '2024-01-04 03:00:00'},
                {'employee_id': self.employee, 'check_in': '2024-01-04 06:00:00', 'check_out': '2024-01-04 07:00:00'}])
            ids = records.ids
            cr.commit()

        keys = [str(uuid4()), str(uuid4())]
        values = [('2024-01-04 02:00:00', '2024-01-04 05:30:00'),
                  ('2024-01-04 04:30:00', '2024-01-04 07:00:00')]

        def correct(current, index):
            record = current['hr.attendance'].browse(ids[index])
            start, end = map(fields.Datetime.to_datetime, values[index])
            current['sat.attendance.correction']._correct(
                record, keys[index], 'Approved synthetic contention correction', start, end)

        outcomes = self.race(lambda e: correct(e, 0), lambda e: correct(e, 1),
            lambda e: e['hr.attendance'].browse(ids).read(['check_in', 'check_out']))
        loser = 1 if outcomes[0] == 'committed' else 0
        with registry.cursor() as cr:
            current = self.environment(cr)
            records = current['hr.attendance'].browse(ids).sorted('check_in')
            self.assertLessEqual(records[0].check_out, records[1].check_in)
            audit = current['sat.attendance.correction'].search([('employee_id', '=', self.employee)])
            self.assertEqual(len(audit), 1)
            self.assertEqual(audit.reference, keys[1 - loser])
            with self.assertRaises(ValidationError), cr.savepoint():
                correct(current, loser)
            self.assertEqual(current['sat.attendance.correction'].search_count([
                ('employee_id', '=', self.employee)]), 1)

    def test_grouped_payment_contention_and_readback(self):
        with registry.cursor() as cr:
            current = self.environment(cr, api.SUPERUSER_ID)
            def account(code, kind, reconcile=False):
                return current['account.account'].create({
                    'name': code, 'code': code, 'account_type': kind, 'reconcile': reconcile,
                    'company_ids': [Command.set([self.company])]})
            payable = account('200000', 'liability_payable', True)
            cash = account('100000', 'asset_cash')
            journal = current['account.journal'].create({'name': self.prefix, 'code': 'HRC',
                'type': 'cash', 'company_id': self.company, 'default_account_id': cash.id})
            journal.outbound_payment_method_line_ids.payment_account_id = cash
            contact = current['res.partner'].create({'name': self.prefix, 'company_id': self.company,
                'property_account_payable_id': payable.id})
            current['hr.employee'].browse(self.employee).work_contact_id = contact
            payments = current['account.payment'].create([{'partner_id': contact.id, 'partner_type': 'supplier',
                'payment_type': 'outbound', 'journal_id': journal.id, 'amount': 80,
                'date': '2024-01-10'} for _ in range(3)])
            payments.action_post()
            self.assertTrue(all(p.state == 'paid' and p.move_id.state == 'posted' for p in payments))
            payment_ids = payments.ids
            current = current(user=self.manager)
            wages = current['sat.employee.wage'].create([
                {'employee_id': self.employee, 'day': f'2024-01-0{i}', 'base_cents': 10000}
                for i in range(1, 5)])
            settlements = current['sat.employee.settlement'].create([
                {'wage_id': wage.id, 'day': '2024-01-10', 'reference': f'{self.prefix}-{i}',
                 'paid_cents': 3000 if i % 2 == 0 else 5000}
                for i, wage in enumerate(wages)])
            ids, wage_ids = settlements.ids, wages.ids
            cr.commit()

        def snapshot(current):
            current['sat.employee.wage'].browse(wage_ids).read(['revision'])

        def match(current, pair, payment):
            current['sat.employee.payment.match']._match('settlement', pair[0], payment, [pair[1]])

        pairs = (ids[:2], ids[2:])
        outcomes = self.race(lambda e: match(e, pairs[0], payment_ids[0]),
                             lambda e: match(e, pairs[1], payment_ids[0]), snapshot)
        remaining = pairs[1] if outcomes[0] == 'committed' else pairs[0]
        self.race(lambda e: match(e, remaining, payment_ids[1]),
                  lambda e: match(e, remaining, payment_ids[2]), snapshot)
        with registry.cursor() as cr:
            current = self.environment(cr)
            evidence = current['sat.employee.payment.match'].search([('employee_id', '=', self.employee)])
            self.assertEqual(len(evidence), 2)
            self.assertEqual(len(set(evidence.payment_id.ids)), 2)
            allocations = [s.id for match in evidence for s in match._settlements()]
            self.assertCountEqual(allocations, ids)
            for match in evidence:
                self.assertEqual(sum(match._settlements().mapped('paid_cents')), 8000)
                self.assertEqual(match.payment_id.amount, 80)
                match._check_payment(match._settlements()[0], match.payment_id)
            self.assertEqual(sum(current['sat.employee.wage'].browse(wage_ids).mapped('outstanding_cents')), 24000)

    def test_salary_stage_commit_discard_and_rollback(self):
        keys = [str(uuid4()), str(uuid4())]
        payload = {'employee_id': str(self.employee), 'kind': 'wage', 'day': '2024-01-01', 'base': '100.25'}

        def snapshot(current):
            current['sat.salary.intent'].search_count([('company_id', '=', self.company)])

        def stage(current, key):
            current['sat.salary.intent']._stage(key, 'record', payload)

        outcomes = self.race(lambda e: stage(e, keys[0]), lambda e: stage(e, keys[1]), snapshot)
        key = keys[0] if outcomes[0] == 'committed' else keys[1]
        with registry.cursor() as cr:
            current = self.environment(cr)
            model = current['sat.salary.intent']
            intent = model.search([('key', '=', key)])
            self.assertEqual(model.search_count([('state', '=', 'pending')]), 1)
            self.assertEqual(model._stage(key, 'record', payload), intent)
            intent_id = intent.id
            # Rollback a native mutation and receipt together before the race.
            with self.assertRaises(ValidationError), cr.savepoint():
                wage = current['sat.employee.wage'].create({'employee_id': self.employee,
                    'day': '2024-01-01', 'base_cents': 10025})
                intent._finish('done', receipt_id=wage.id)
                raise ValidationError('synthetic interrupted transaction')
            self.assertEqual(intent.state, 'pending')
            self.assertEqual(current['sat.employee.wage'].search_count([('employee_id', '=', self.employee)]), 0)

        def pending(current):
            intent = current['sat.salary.intent'].browse(intent_id)
            if not intent.try_lock_for_update() or intent.state != 'pending':
                raise ValidationError('Request is not pending.')
            return intent

        def commit(current):
            intent = pending(current)
            wage = current['sat.employee.wage'].create({'employee_id': self.employee,
                'day': '2024-01-01', 'base_cents': 10025})
            intent._finish('done', receipt_id=wage.id)

        def discard(current):
            pending(current)._finish('rejected', error='Unsubmitted request discarded by operator.')

        self.race(commit, discard, lambda e: e['sat.salary.intent'].browse(intent_id).read(['state']))
        with registry.cursor() as cr:
            current = self.environment(cr)
            intent = current['sat.salary.intent'].browse(intent_id)
            wages = current['sat.employee.wage'].search([('employee_id', '=', self.employee)])
            self.assertFalse(intent.payload)
            if intent.state == 'done':
                self.assertEqual(wages.ids, [intent.receipt_id])
                self.assertEqual(wages.gross_cents, 10025)
            else:
                self.assertEqual(intent.state, 'rejected')
                self.assertFalse(wages)
            self.assertEqual(current['sat.salary.intent']._stage(key, 'record', payload), intent)


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(HRIntegrity))
if not result.wasSuccessful() or result.testsRun != 4:
    raise SystemExit(1)
print('Independent committed HR integrity passed')
