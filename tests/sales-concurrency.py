"""Run against an isolated, synthetic staging database (not HttpCase's shared cursor).

Set SAT_URL, SAT_DB, SAT_USER, SAT_PASSWORD, SAT_WAREHOUSE, SAT_CUSTOMER,
SAT_PRODUCT, SAT_TEMPLATE, SAT_QUANTITY. The selected variant must have exactly
SAT_QUANTITY available, no existing reservations, and be invoiceable on ordered
quantities in a one-step warehouse. Use a disposable test account/database only.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import requests


def main():
    base = os.environ['SAT_URL'].rstrip('/')
    database = os.environ['SAT_DB']
    user = os.environ['SAT_USER']
    password = os.environ['SAT_PASSWORD']
    warehouse, customer, product, template, quantity = (
        int(os.environ['SAT_' + name]) for name in
        ('WAREHOUSE', 'CUSTOMER', 'PRODUCT', 'TEMPLATE', 'QUANTITY'))

    def session():
        client = requests.Session()
        response = client.post(base + '/web/session/authenticate', json={
            'jsonrpc': '2.0', 'method': 'call',
            'params': {'db': database, 'login': user, 'password': password},
        }, timeout=30)
        assert response.json().get('result', {}).get('uid'), 'Authentication failed'
        options = client.get(base + '/sat/api/sales/options', timeout=30)
        options.raise_for_status()
        return client, options.json()['csrf'], options.json()['scope']

    def stock(client):
        response = client.get(base + '/sat/api/stock', params={
            'template_id': template, 'warehouse_id': warehouse,
        }, timeout=30)
        response.raise_for_status()
        row = next(row for row in response.json()['rows'] if row['id'] == product)
        return row['onHand'], row['reserved'], row['available']

    def send(client, csrf, scope, action, data):
        return client.post(base + '/sat/api/sales/' + action, data={
            'csrf_token': csrf, 'payload': json.dumps(dict(data, scope=scope)),
        }, timeout=60)

    clients = [session(), session()]
    try:
        initial = stock(clients[0][0])
        assert initial == (quantity, 0, quantity), initial
        barrier = Barrier(2)

        def order(index):
            client, csrf, scope = clients[index]
            data = {'key': str(uuid4()), 'warehouseId': warehouse, 'customerId': customer,
                    'items': [{'productId': product, 'quantity': quantity, 'price': None}]}
            barrier.wait(timeout=10)
            return index, data, send(client, csrf, scope, 'generate', data)

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(order, range(2)))
        winners = [(i, data, response.json()) for i, data, response in results
                   if response.status_code == 200]
        assert len(winners) == 1, [response.status_code for _, _, response in results]
        loser = next((i, data, response) for i, data, response in results
                     if response.status_code != 200)
        assert loser[2].status_code == 409, loser[2].status_code
        index, data, bill = winners[0]
        assert bill['fulfillment'] == 'reserved', bill
        client, csrf, scope = clients[index]
        assert stock(client) == (quantity, quantity, 0)
        retry = send(client, csrf, scope, 'generate', data)
        retry.raise_for_status()
        assert retry.json()['id'] == bill['id']
        loser_client, loser_csrf, loser_scope = clients[loser[0]]
        assert send(loser_client, loser_csrf, loser_scope, 'generate', loser[1]).status_code == 409
        cancelled = send(client, csrf, scope, 'cancel', {'key': str(uuid4()), 'orderId': bill['id']})
        cancelled.raise_for_status()
        assert cancelled.json()['fulfillment'] == 'cancelled'
        assert stock(client) == initial
        print('Concurrent final-stock reservation, retry and release passed.')
    finally:
        for client, _, _ in clients:
            client.close()


if __name__ == '__main__':
    main()
