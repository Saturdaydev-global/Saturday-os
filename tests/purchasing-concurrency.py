"""Run native Odoo payment races against a disposable synthetic staging database.

Required: SAT_PURCHASING_DISPOSABLE=1, SAT_URL, SAT_DB, SAT_USER, SAT_PASSWORD,
SAT_COMPANY, SAT_BILL, SAT_JOURNAL, SAT_METHOD, SAT_AMOUNT, SAT_PAYMENT_DATE.
Use a posted synthetic LKR vendor bill with no other activity during the test,
a native cash/bank payment method configured with an outstanding account, and
an authorized non-admin accounting user. This script posts real test payments
and settles the bill; discard the isolated database afterwards. Never use a
client database. Install requests in the test environment if needed.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import requests


class RpcError(Exception):
    pass


def main():
    if os.environ.get('SAT_PURCHASING_DISPOSABLE') != '1':
        raise SystemExit('Explicit disposable synthetic database confirmation required.')
    url = os.environ['SAT_URL'].rstrip('/')
    database = os.environ['SAT_DB']
    company, bill, journal, method = (
        int(os.environ['SAT_' + name])
        for name in ('COMPANY', 'BILL', 'JOURNAL', 'METHOD')
    )
    amount = Decimal(os.environ['SAT_AMOUNT'])
    date = os.environ['SAT_PAYMENT_DATE']
    assert amount.is_finite() and amount > 0 and amount == amount.quantize(Decimal('0.01'))
    context = {'allowed_company_ids': [company]}
    wizard_context = dict(context, active_model='account.move', active_ids=[bill])
    reference = 'TEST-' + uuid4().hex.upper()

    def post(client, route, params):
        response = client.post(url + route, json={
            'jsonrpc': '2.0', 'method': 'call', 'params': params,
        }, timeout=60)
        response.raise_for_status()
        data = response.json()
        if 'error' in data:
            raise RpcError(data['error'].get('data', {}).get('name', 'unknown RPC error'))
        return data['result']

    def connect():
        client = requests.Session()
        try:
            result = post(client, '/web/session/authenticate', {
                'db': database, 'login': os.environ['SAT_USER'],
                'password': os.environ['SAT_PASSWORD'],
            })
            assert result.get('uid') and result['uid'] != 1, 'Use a non-admin test user.'
            return client
        except BaseException:
            client.close()
            raise

    def rpc(client, model, function, args, ctx=context, **kwargs):
        return post(client, '/web/dataset/call_kw', {
            'model': model, 'method': function, 'args': args,
            'kwargs': dict(kwargs, context=ctx),
        })

    def read_bill(client):
        return rpc(client, 'account.move', 'read', [[bill]],
                   fields=['move_type', 'state', 'company_id', 'currency_id', 'amount_residual'])[0]

    def residual(client):
        return Decimal(str(read_bill(client)['amount_residual']))

    def create_wizard(client, ref, value, currency):
        return rpc(client, 'account.payment.register', 'create', [{
            'journal_id': journal, 'payment_method_line_id': method,
            'currency_id': currency, 'amount': float(value),
            'payment_date': date, 'communication': ref,
            'payment_difference_handling': 'open', 'sat_vendor_intent_ref': ref,
        }], ctx=wizard_context)

    def pay(client, wizard):
        return rpc(client, 'account.payment.register', 'action_create_payments',
                   [[wizard]], ctx=wizard_context)['res_id']

    def race(clients, wizards):
        barrier = Barrier(2)

        def submit(index):
            barrier.wait(timeout=10)
            try:
                return pay(clients[index], wizards[index]), None
            except RpcError as error:
                return None, str(error)

        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(submit, range(2)))

    def payments(client, ref):
        return rpc(client, 'account.payment', 'search_read', [[
            ['company_id', '=', company], ['sat_vendor_intent_ref', '=', ref],
        ]], fields=['id', 'amount', 'state'])

    clients = []
    try:
        clients.append(connect())
        clients.append(connect())
        record = read_bill(clients[0])
        assert record['state'] == 'posted' and record['move_type'] == 'in_invoice'
        assert record['company_id'][0] == company
        currency = record['currency_id'][0]
        assert rpc(clients[0], 'res.currency', 'read', [[currency]], fields=['name'])[0]['name'] == 'LKR'
        initial = residual(clients[0])
        assert initial >= 2 * amount, 'Use a bill with enough residual to expose duplicate partial payment.'

        # Separate wizard-creation requests and separate authenticated transactions.
        wizards = [create_wizard(client, reference, amount, currency) for client in clients]
        assert wizards[0] != wizards[1]
        result = race(clients, wizards)
        contention = {'odoo.exceptions.LockError', 'psycopg2.errors.SerializationFailure',
                      'psycopg2.errors.DeadlockDetected'}
        assert all(error is None or error in contention for _, error in result), result
        ids = {payment for payment, _ in result if payment is not None}
        assert len(ids) == 1, result

        # Discard the original response and reconnect with a recreated wizard.
        clients.append(connect())
        retry = create_wizard(clients[2], reference, amount, currency)
        assert pay(clients[2], retry) in ids
        rows = payments(clients[2], reference)
        assert len(rows) == 1 and rows[0]['id'] in ids
        assert Decimal(str(rows[0]['amount'])) == amount
        assert residual(clients[2]) == initial - amount

        # Two distinct intents attempt to consume the same remaining payable.
        remaining = residual(clients[2])
        refs = [reference + '-A', reference + '-B']
        competing = [create_wizard(client, ref, remaining, currency)
                     for client, ref in zip(clients[:2], refs)]
        result = race(clients[:2], competing)
        allowed = contention | {'odoo.exceptions.ValidationError'}
        assert sum(payment is not None for payment, _ in result) == 1, result
        assert all(error is None or error in allowed for _, error in result), result
        posted = sum(len(payments(clients[2], ref)) for ref in refs)
        assert posted == 1 and residual(clients[2]) == 0
        print('Independent vendor payment replay and competing payable contention passed.')
    finally:
        for client in clients:
            client.close()


if __name__ == '__main__':
    main()
