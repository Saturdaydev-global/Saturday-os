"""Real HTTP races using independent authenticated sessions and committed fixtures."""
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path
from threading import Barrier
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, build_opener, HTTPCookieProcessor
from uuid import uuid4


class Session:
    def __init__(self, origin, login, password):
        self.origin = origin
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        status, data = self.request("/web/session/authenticate", {
            "jsonrpc": "2.0", "method": "call", "id": 1,
            "params": {"db": "saturday", "login": login, "password": password},
        }, rpc=True)
        assert status == 200 and data.get("result", {}).get("uid"), "Authentication failed"
        status, self.options = self.request("/sat/api/sales/options")
        assert status == 200, "Sales options unavailable"

    def request(self, path, data=None, rpc=False):
        body = None if data is None else (
            json.dumps(data).encode() if rpc else urlencode(data).encode())
        headers = {"Accept": "application/json"}
        if rpc:
            headers["Content-Type"] = "application/json"
        try:
            response = self.opener.open(Request(self.origin + path, body, headers), timeout=45)
        except HTTPError as error:
            response = error
        with response:
            content = response.read()
            if "application/json" in response.headers.get("Content-Type", ""):
                return response.status, json.loads(content)
            return response.status, None

    def post(self, action, payload):
        return self.request("/sat/api/sales/" + action, {
            "csrf_token": self.options["csrf"],
            "payload": json.dumps(dict(payload, scope=self.options["scope"])),
        })


class CommittedSalesRace(unittest.TestCase):
    def test_st03_sale02_committed_races(self):
        self.assertEqual(os.environ.get("SAT_QA_DISPOSABLE"), "1")
        origin = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        self.assertIn(urlparse(origin).hostname, ("localhost", "127.0.0.1", "::1"))
        fixture = json.loads(Path(os.environ["SAT_QA_SALES_FIXTURE"]).read_text())
        password = os.environ["SAT_QA_PASSWORD"]

        def session(login):
            return Session(origin, login, password)

        a, b = session("qa_sale_a"), session("qa_sale_b")
        self.assertNotEqual(a.options["scope"], b.options["scope"])

        def intent(quantity):
            return {"key": str(uuid4()), "warehouseId": fixture["warehouse"],
                    "customerId": fixture["customer"], "items": [
                        {"productId": p, "quantity": quantity, "price": None}
                        for p in fixture["products"]]}

        def stock(operator, on_hand, free):
            for template in fixture["templates"]:
                status, data = operator.request("/sat/api/stock?" + urlencode({
                    "template_id": template, "warehouse_id": fixture["warehouse"],
                }))
                self.assertEqual(status, 200)
                self.assertEqual(data["count"], 1)
                row = data["rows"][0]
                self.assertEqual((row["onHand"], row["reserved"], row["available"]),
                                 (on_hand, on_hand - free, free))

        def race(action, pairs):
            barrier = Barrier(2, timeout=10)

            def run(pair):
                operator, payload = pair
                barrier.wait()
                return operator.post(action, payload)

            with ThreadPoolExecutor(max_workers=2) as pool:
                return list(pool.map(run, pairs))

        stock(a, 10, 10)
        intents = [intent(10), intent(10)]
        results = race("generate", [(a, intents[0]), (b, intents[1])])
        self.assertEqual(sorted(status for status, _ in results), [200, 409], results)
        winner = next(i for i, result in enumerate(results) if result[0] == 200)
        operator = (a, b)[winner]
        login = ("qa_sale_a", "qa_sale_b")[winner]
        bill = results[winner][1]
        self.assertEqual((bill["total"], bill["currency"], bill["fulfillment"]),
                         (2000, "LKR", "reserved"))
        self.assertEqual(bill["outcome"], "committed")
        stock(a, 10, 0)
        # A new independent session proves the HTTP response survived commit.
        fresh = session(login)
        status, replay = fresh.post("generate", intents[winner])
        self.assertEqual(status, 200)
        self.assertEqual((replay["id"], replay["invoiceId"]), (bill["id"], bill["invoiceId"]))
        status, cancelled = operator.post("cancel", {"key": str(uuid4()), "orderId": bill["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(cancelled["fulfillment"], "cancelled")
        stock(b, 10, 10)

        # Concurrent same-key generation: only one posted bill and allocation.
        shared = intent(2)
        first, second = race("generate", [(operator, shared), (fresh, shared)])
        self.assertIn(200, (first[0], second[0]))
        self.assertTrue(all(s in (200, 409) for s, _ in (first, second)))
        success = next(data for status, data in (first, second) if status == 200)
        status, replay = session(login).post("generate", shared)
        self.assertEqual(status, 200)
        self.assertEqual((replay["id"], replay["invoiceId"]), (success["id"], success["invoiceId"]))
        for status, data in (first, second):
            if status == 200:
                self.assertEqual((data["id"], data["invoiceId"]), (success["id"], success["invoiceId"]))
        stock(a, 10, 8)
        changed = dict(shared, items=[dict(shared["items"][0], quantity=1)])
        self.assertEqual(fresh.post("generate", changed)[0], 409)

        payment = {"key": str(uuid4()), "orderId": success["id"],
                   "amount": "150.00", "methodId": fixture["method"]}
        results = race("payment", [(operator, payment), (fresh, payment)])
        self.assertIn(200, [status for status, _ in results])
        self.assertTrue(all(status in (200, 409) for status, _ in results))
        fresh = session(login)
        status, replay = fresh.post("payment", payment)
        self.assertEqual(status, 200)
        self.assertEqual(replay["outstanding"], 250)
        self.assertEqual(fresh.post("payment", dict(payment, amount="151.00"))[0], 409)
        status, final = fresh.post("payment", dict(payment, key=str(uuid4()), amount="250.00"))
        self.assertEqual(status, 200)
        self.assertEqual(final["outstanding"], 0)
        stock(a, 10, 8)
        status, delivered = fresh.post("dispatch", {"key": str(uuid4()), "orderId": success["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(delivered["fulfillment"], "dispatched")
        stock(b, 8, 8)
        status, reopened = session(login).request("/sat/api/sales/order/" + str(success["id"]))
        self.assertEqual(status, 200)
        self.assertEqual((reopened["outstanding"], reopened["fulfillment"]), (0, "dispatched"))
        for download in (0, 1):
            path = "/sat/api/sales/bill/" + str(success["id"]) + "?download=" + str(download)
            with fresh.opener.open(origin + path, timeout=90) as response:
                self.assertEqual(response.status, 200)
                self.assertIn("application/pdf", response.headers.get("Content-Type", ""))
                self.assertIn("attachment" if download else "inline",
                              response.headers.get("Content-Disposition", ""))
                self.assertTrue(response.read().startswith(b"%PDF-"))
        print("Committed independent-session races: last stock, cancellation, same-key bill/payment, dispatch, PDF")


if __name__ == "__main__":
    unittest.main(verbosity=2)
