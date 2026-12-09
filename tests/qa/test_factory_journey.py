"""Committed receipt, manufacturing, release, billing and dispatch through real Odoo HTTP."""
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from zoneinfo import ZoneInfo
from http.cookiejar import CookieJar
from pathlib import Path
from threading import Barrier
from urllib.parse import urlencode, urlparse
from urllib.request import build_opener, HTTPCookieProcessor
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from test_sales_concurrency import Session


class RpcFailure(Exception):
    pass


class FactorySession(Session):
    def __init__(self, origin, login, password):
        self.origin = origin
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        status, data = self.request("/web/session/authenticate", {
            "jsonrpc": "2.0", "method": "call", "id": 1,
            "params": {"db": "saturday", "login": login, "password": password},
        }, rpc=True)
        assert status == 200 and data.get("result", {}).get("uid"), "Authentication failed"
        self.uid = data["result"]["uid"]
        assert self.uid != 1

    def rpc(self, model, method, args, context, expect_void=False, **kwargs):
        status, result = self.request("/web/dataset/call_kw", {
            "jsonrpc": "2.0", "method": "call", "id": 2,
            "params": {"model": model, "method": method, "args": args,
                       "kwargs": dict(kwargs, context=context)},
        }, rpc=True)
        assert status == 200 and result is not None
        if "error" in result:
            raise RpcFailure(result["error"].get("data", {}).get("name", "unknown"))
        if expect_void:
            assert result.get("jsonrpc") == "2.0" and result.get("id") == 2, result
            assert result.get("result") is None or result["result"] is False, result
            return None
        return result["result"]


def race(function, pairs):
    barrier = Barrier(2, timeout=10)

    def run(pair):
        barrier.wait()
        return function(*pair)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(run, pairs))


class FactoryJourney(unittest.TestCase):
    def test_committed_factory_journey(self):
        self.assertEqual(os.environ.get("SAT_QA_DISPOSABLE"), "1")
        origin = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        self.assertIn(urlparse(origin).hostname, ("localhost", "127.0.0.1", "::1"))
        f = json.loads(Path(os.environ["SAT_QA_FACTORY_FIXTURE"]).read_text())
        password = os.environ["SAT_QA_PASSWORD"]
        ctx = {"allowed_company_ids": [f["company"]]}

        def session(role):
            return FactorySession(origin, "qa_factory_" + role, password)

        def sales(role):
            return Session(origin, "qa_factory_sales_" + role, password)

        buyer, buyer_retry = session("buyer"), session("buyer")

        def rpc(model, method, args, client=buyer, context=ctx, **kwargs):
            return client.rpc(model, method, args, context, **kwargs)

        def read(model, record, fields):
            return rpc(model, "read", [[record]], fields=fields)[0]

        def stock(client, on_hand, available):
            status, data = client.request("/sat/api/stock?" + urlencode({
                "template_id": f["template"], "warehouse_id": f["warehouse"],
            }))
            self.assertEqual(status, 200, data)
            self.assertEqual(data["count"], 1)
            row = data["rows"][0]
            self.assertEqual((row["id"], row["onHand"], row["reserved"], row["available"]),
                             (f["finished"], on_hand, on_hand - available, available))

        denied, foreign = session("denied"), session("foreign")
        self.assertEqual(denied.request("/sat/api/production/options")[0], 403)
        self.assertEqual(denied.request("/sat/api/sales/options")[0], 403)
        self.assertEqual(foreign.request("/sat/api/stock?" + urlencode({
            "template_id": f["template"], "warehouse_id": f["warehouse"],
        }))[0], 404)
        with self.assertRaisesRegex(RpcFailure, "AccessError"):
            rpc("purchase.order", "create", [{"partner_id": f["supplier"]}], client=denied)

        full_day = os.environ.get("SAT_QA_FACTORY_FULL_DAY") == "1"
        business_day = datetime.now(ZoneInfo("Asia/Colombo")).date().isoformat() if full_day else "2026-12-07"
        if full_day:
            from full_factory_day import FactoryDay
            day = FactoryDay(self, f, business_day, session, sales, rpc)
            day.arrival()

        order = rpc("purchase.order", "create", [{
            "partner_id": f["supplier"], "company_id": f["company"],
            "currency_id": f["currency"], "picking_type_id": f["receipt_type"],
            "order_line": [[0, 0, {
                "product_id": f["raw"], "product_qty": 2000, "product_uom_id": f["raw_uom"],
                "price_unit": 2, "date_planned": business_day + " 00:00:00", "tax_ids": [[5, 0, 0]],
            }]],
        }])
        rpc("purchase.order", "button_confirm", [[order]])
        receipt, = read("purchase.order", order, ["picking_ids"])["picking_ids"]
        move, = read("stock.picking", receipt, ["move_ids"])["move_ids"]
        rpc("stock.move", "write", [[move], {"quantity": 2000, "picked": True}])
        with self.assertRaisesRegex(RpcFailure, "ValidationError"):
            rpc("stock.picking", "button_validate", [[receipt]])
        self.assertNotEqual(read("stock.picking", receipt, ["state"])["state"], "done")
        rpc("stock.picking", "write", [[receipt], {
            "sat_delivery_note": "QA-FACTORY-RECEIPT", "sat_supplier_representative": "QA Representative",
            "sat_receiving_employee_id": f["employee"],
        }])

        def receive(client):
            try:
                rpc("stock.picking", "button_validate", [[receipt]], client=client)
                return "success"
            except RpcFailure as error:
                return str(error)

        results = race(receive, [(buyer,), (buyer_retry,)])
        self.assertIn("success", results)
        self.assertTrue(all(r in {"success", "odoo.exceptions.UserError",
                                  "odoo.exceptions.ValidationError", "odoo.exceptions.LockError",
                                  "psycopg2.errors.SerializationFailure"} for r in results), results)
        self.assertEqual(read("stock.picking", receipt, ["state"])["state"], "done")
        line, = read("purchase.order", order, ["order_line"])["order_line"]
        self.assertEqual(read("purchase.order.line", line, ["qty_received"])["qty_received"], 2000)
        rpc("purchase.order", "action_create_invoice", [[order]])
        bill, = read("purchase.order", order, ["invoice_ids"])["invoice_ids"]
        rpc("account.move", "write", [[bill], {"invoice_date": business_day, "ref": "QA-FACTORY-BILL"}])
        rpc("account.move", "action_post", [[bill]])
        self.assertEqual(read("account.move", bill, ["amount_residual"])["amount_residual"], 4000)
        with self.assertRaisesRegex(RpcFailure, "UserError"):
            rpc("purchase.order", "action_create_invoice", [[order]])

        def vendor_pay(client, amount, reference):
            context = dict(ctx, active_model="account.move", active_ids=[bill])
            wizard = rpc("account.payment.register", "create", [{
                "journal_id": f["journal"], "payment_method_line_id": f["outbound"],
                "amount": amount, "currency_id": f["currency"], "payment_date": business_day,
                "communication": reference, "payment_difference_handling": "open",
                "sat_vendor_intent_ref": reference,
            }], client=client, context=context)
            return rpc("account.payment.register", "action_create_payments", [[wizard]],
                       client=client, context=context)["res_id"]

        payment = vendor_pay(buyer, 1000, "QA-FACTORY-V1")
        self.assertEqual(vendor_pay(buyer_retry, 1000, "QA-FACTORY-V1"), payment)
        self.assertNotEqual(vendor_pay(buyer_retry, 500, "QA-FACTORY-V2"), payment)
        self.assertEqual(read("account.move", bill, ["amount_residual"])["amount_residual"], 2500)

        worker, retry, manager = session("worker"), session("worker"), session("manager")
        options = {}
        for client in (worker, retry, manager):
            status, data = client.request("/sat/api/production/options")
            self.assertEqual(status, 200, data)
            options[client] = data
        self.assertFalse(options[worker]["canRelease"])
        self.assertTrue(options[manager]["canRelease"])

        def record(client, payload):
            return client.request("/sat/api/production/record", {
                "csrf_token": options[client]["csrf"], "payload": json.dumps(payload),
            })

        def release(client, batch_id):
            return client.request("/sat/api/production/release", {
                "csrf_token": options[client]["csrf"], "batch_id": str(batch_id),
                "additional_rejected": "0", "additional_damaged": "0",
            })

        entry = {
            "requestKey": str(uuid4()), "date": business_day if full_day else str(date.today()), "productId": f["finished"],
            "companyId": f["company"], "userId": worker.uid, "warehouseId": f["warehouse"],
            "employeeId": f["employee"], "produced": 1000, "rejected": 25, "damaged": 0,
            "materials": {str(f["bom_line"]): 1010},
        }
        self.assertEqual(record(worker, dict(entry, rejected=1001))[0], 400)
        shortage = record(worker, dict(entry, materials={str(f["bom_line"]): 3000}))
        self.assertEqual(shortage[0], 400, shortage)
        self.assertFalse(shortage[1]["recorded"])
        results = race(record, [(worker, entry), (retry, entry)])
        self.assertIn(200, [status for status, _ in results], results)
        self.assertTrue(all(status in (200, 409) for status, _ in results), results)
        status, batch = record(retry, entry)
        self.assertEqual(status, 200, batch)
        self.assertEqual((batch["produced"], batch["rejected"], batch["saleable"]), (1000, 25, 0))
        self.assertEqual(batch["materials"][0]["quantity"], 1010)
        for status, result in results:
            if status == 200:
                self.assertEqual(result["id"], batch["id"])
            else:
                self.assertIsNot(result.get("recorded"), False)
        self.assertEqual(record(retry, dict(entry, rejected=26))[0], 409)

        # Exercise the UI's saved exact request after a committed response was lost.
        # The original concurrent API write and audit remain unchanged.
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                context = browser.new_context(base_url=origin, service_workers="block")
                response = context.request.post("/web/session/authenticate", data={
                    "jsonrpc": "2.0", "method": "call", "id": 4,
                    "params": {"db": "saturday", "login": "qa_factory_worker", "password": password},
                })
                self.assertTrue(response.json().get("result", {}).get("uid"))
                page = context.new_page()
                page.goto("/sat/?production=1")
                expect(page.get_by_role("button", name="Record production")).to_be_visible()
                scope = context.request.get("/sat/api/production/options").json()["scope"]
                page.evaluate("([key, value]) => localStorage.setItem(key, value)", [
                    "sat.production.pending.v2:" + scope, json.dumps(entry),
                ])
                page.reload()
                expect(page.get_by_role("button", name="Retry entry")).to_be_enabled()
                def lose_response(route):
                    response = route.fetch()
                    self.assertEqual(response.status, 200)
                    route.abort()
                page.route("**/sat/api/production/record", lose_response)
                page.get_by_role("button", name="Retry entry").click()
                expect(page.get_by_role("alert")).to_be_visible()
                page.close()
                page = context.new_page()
                page.goto("/sat/?production=1")
                expect(page.get_by_role("button", name="Retry entry")).to_be_enabled()
                page.get_by_role("button", name="Retry entry").click()
                expect(page.get_by_text("Batch " + batch["name"] + " recorded.", exact=False)).to_be_visible()
                expect(page.get_by_role("button", name="Retry entry")).to_have_count(0)
                self.assertIsNone(page.evaluate("key => localStorage.getItem(key)", "sat.production.pending.v2:" + scope))
                context.close()
            finally:
                browser.close()

        a, b = sales("a"), sales("b")
        stock(a, 0, 0)

        def intent(qty):
            return {"key": str(uuid4()), "warehouseId": f["warehouse"], "customerId": f["customer"],
                    "items": [{"productId": f["finished"], "quantity": qty, "price": None}]}

        self.assertEqual(a.post("generate", intent(1))[0], 409)
        self.assertEqual(release(worker, batch["id"])[0], 403)
        status, released = release(manager, batch["id"])
        self.assertEqual(status, 200, released)
        self.assertEqual(released["saleable"], 975)
        self.assertEqual(release(manager, batch["id"])[1]["saleable"], 975)
        stock(a, 975, 975)

        # Disconnect the real browser after seeing this exact released lot.
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                context = browser.new_context(base_url=origin, service_workers="block")
                response = context.request.post("/web/session/authenticate", data={
                    "jsonrpc": "2.0", "method": "call", "id": 3,
                    "params": {"db": "saturday", "login": "qa_factory_sales_a", "password": password},
                })
                self.assertTrue(response.json().get("result", {}).get("uid"))
                page = context.new_page()
                page.goto("/sat/")
                page.get_by_role("combobox", name="Product", exact=True).select_option(str(f["template"]))
                page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(f["warehouse"]))
                page.get_by_label("Required quantity").fill("975")
                expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
                context.set_offline(True)
                expect(page.get_by_text("Enough stock", exact=True)).to_have_count(0)
                expect(page.get_by_role("button", name="Refresh")).to_be_disabled()
                context.set_offline(False)
                expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
                context.close()
            finally:
                browser.close()

        intents = [intent(975), intent(975)]
        if full_day:
            # Customer creation and last-stock reservation are one real transaction.
            for payload in intents:
                payload.update(customerId=None, customerName="QA Factory Customer")
        results = race(lambda client, payload: client.post("generate", payload),
                       [(a, intents[0]), (b, intents[1])])
        self.assertEqual(sorted(status for status, _ in results), [200, 409], results)
        winner = next(i for i, result in enumerate(results) if result[0] == 200)
        operator = (a, b)[winner]
        login = ("a", "b")[winner]
        bill = results[winner][1]
        self.assertEqual((bill["total"], bill["currency"], bill["fulfillment"]), (97500, "LKR", "reserved"))
        stock(b, 975, 0)
        fresh = sales(login)
        status, replay = fresh.post("generate", intents[winner])
        self.assertEqual(status, 200, replay)
        self.assertEqual((replay["id"], replay["invoiceId"]), (bill["id"], bill["invoiceId"]))
        payment = {"key": str(uuid4()), "orderId": bill["id"], "amount": "50000.00", "methodId": f["inbound"]}
        results = race(lambda client, payload: client.post("payment", payload),
                       [(operator, payment), (fresh, payment)])
        self.assertIn(200, [status for status, _ in results], results)
        self.assertTrue(all(status in (200, 409) for status, _ in results), results)
        fresh = sales(login)
        status, paid = fresh.post("payment", payment)
        self.assertEqual(status, 200, paid)
        self.assertEqual(paid["outstanding"], 47500)
        self.assertEqual(fresh.post("payment", dict(payment, amount="50001.00"))[0], 409)
        status, final = fresh.post("payment", dict(payment, key=str(uuid4()), amount="47500.00"))
        self.assertEqual(status, 200, final)
        self.assertEqual(final["outstanding"], 0)
        stock(a, 975, 0)
        dispatch = {"key": str(uuid4()), "orderId": bill["id"]}
        status, delivered = fresh.post("dispatch", dispatch)
        self.assertEqual(status, 200, delivered)
        self.assertEqual(delivered["fulfillment"], "dispatched")
        self.assertEqual(fresh.post("dispatch", dispatch)[1]["fulfillment"], "dispatched")
        stock(a, 0, 0)
        self.assertEqual(fresh.post("cancel", {"key": str(uuid4()), "orderId": bill["id"]})[0], 409)
        with fresh.opener.open(origin + "/sat/api/sales/bill/" + str(bill["id"]) + "?download=1", timeout=90) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("application/pdf", response.headers.get("Content-Type", ""))
            self.assertTrue(response.read().startswith(b"%PDF-"))
        # Distinct production requests now compete for the remaining 990 units.
        # A winning second batch stays held, so finished stock remains unsaleable.
        status, materials = a.request("/sat/api/purchasing?" + urlencode({"warehouse_id": f["warehouse"]}))
        self.assertEqual(status, 200, materials)
        raw_row = next(row for row in materials["rows"] if row["id"] == f["raw"])
        self.assertEqual((raw_row["onHand"], raw_row["available"]), (990, 990))
        competing = [
            dict(entry, requestKey=str(uuid4()), produced=700, rejected=0,
                 materials={str(f["bom_line"]): 700})
            for _ in range(2)
        ]
        results = race(record, [(worker, competing[0]), (retry, competing[1])])
        self.assertEqual(sum(status == 200 for status, _ in results), 1, results)
        self.assertTrue(all(status in (200, 400, 409) for status, _ in results), results)
        loser = next(i for i, result in enumerate(results) if result[0] != 200)
        status, rejected = record(retry, competing[loser])
        self.assertEqual(status, 400, rejected)
        self.assertFalse(rejected["recorded"])
        stock(a, 0, 0)
        self.assertEqual(a.post("generate", intent(1))[0], 409)
        status, materials = a.request("/sat/api/purchasing?" + urlencode({"warehouse_id": f["warehouse"]}))
        self.assertEqual(status, 200, materials)
        raw_row = next(row for row in materials["rows"] if row["id"] == f["raw"])
        self.assertEqual((raw_row["onHand"], raw_row["available"]), (290, 290))
        if full_day:
            day.finish(bill["id"], batch["id"], a, stock, worker)
        print("Committed factory journey passed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
