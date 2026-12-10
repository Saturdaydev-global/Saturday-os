"""Extend the existing committed factory journey without mocking native writes."""
from datetime import date, timedelta
import json
from urllib.parse import urlencode
from uuid import uuid4


class FactoryDay:
    def __init__(self, case, fixture, day, session, sales, rpc):
        self.case, self.f, self.day = case, fixture, day
        self.session, self.sales, self.rpc = session, sales, rpc
        self.employee = fixture["employee"]

    def get(self, client, path, **params):
        status, data = client.request(path + ("?" + urlencode(params) if params else ""))
        self.case.assertEqual(status, 200, data)
        return data

    def post(self, client, path, payload):
        status, data = client.request(path, payload)
        self.case.assertEqual(status, 200, data)
        return data

    def arrival(self):
        hr = self.session("hr")
        options = self.get(hr, "/sat/api/employees", query="QA Factory Receiver", day=self.day)
        self.case.assertEqual(options["count"], 1)
        self.case.assertIsNone(options["rows"][0]["openId"])
        self.attendance_request = {
            "employee_id": str(self.employee), "action": "arrival",
            "request_key": str(uuid4()), "scope": options["scope"],
        }
        path = "/sat/api/employees/attendance"
        result = self.post(hr, path, dict(self.attendance_request, csrf_token=options["csrf"]))
        self.attendance = result["id"]
        fresh = self.session("hr")
        options = self.get(fresh, "/sat/api/employees", day=self.day)
        replay = self.post(fresh, path, dict(self.attendance_request, csrf_token=options["csrf"]))
        self.case.assertEqual(replay["id"], self.attendance)
        status, _ = fresh.request(path, dict(self.attendance_request, csrf_token=options["csrf"], request_key=str(uuid4())))
        self.case.assertEqual(status, 409)

    def return_goods(self, order, operator, stock):
        manager = self.sales("manager")
        path = "/sat/api/sales/returns/" + str(order)
        self.case.assertEqual(operator.request(path)[0], 403)
        row, = self.get(manager, path)["rows"]
        self.case.assertEqual((row["remaining"], row["productId"]), (975, self.f["finished"]))
        self.case.assertTrue(row["lotId"])
        intent = {"key": str(uuid4()), "orderId": order, "reason": "Synthetic customer return",
                  "approveCredit": True, "items": [{"rowKey": row["key"], "good": 3, "damaged": 2}]}
        self.case.assertEqual(operator.post("return", intent)[0], 403)
        status, returned = manager.post("return", intent)
        self.case.assertEqual(status, 200, returned)
        self.case.assertEqual(returned["fulfillment"], "partially returned")
        credit, = returned["credits"]
        self.case.assertEqual((credit["total"], credit["outstanding"]), (500, 500))
        fresh = self.sales("manager")
        self.case.assertEqual(fresh.post("return", intent)[1]["credits"], returned["credits"])
        stock(operator, 3, 3)
        refund = {"key": str(uuid4()), "orderId": order, "creditId": credit["id"], "amount": "200",
                  "methodId": self.f["outbound"], "reference": "QA-FACTORY-REFUND", "approved": True}
        status, refunded = fresh.post("refund", refund)
        self.case.assertEqual(status, 200, refunded)
        self.case.assertEqual(refunded["credits"][0]["outstanding"], 300)
        self.case.assertEqual(self.sales("manager").post("refund", refund)[1]["credits"], refunded["credits"])
        stock(operator, 3, 3)

    def utility(self):
        finance = self.session("buyer")
        options = self.get(finance, "/sat/api/expenses/options")
        def write(action, data):
            return self.post(finance, "/sat/api/expenses/write/" + action, {
                "csrf_token": options["csrf"], "scope": options["scope"], "payload": json.dumps(data),
            })["result"]
        accounts = []
        for kind, count in (("water", 4), ("electricity", 5)):
            for n in range(count):
                entry = {"kind": kind, "name": f"QA Factory {kind} {n + 1}",
                         "reference": f"QA-FD-{kind}-{n + 1}", "supplierId": self.f["utility_supplier"]}
                accounts.append(write("utility", entry)["id"])
        self.case.assertEqual(len(set(accounts)), 9)
        due = (date.fromisoformat(self.day) + timedelta(days=14)).isoformat()
        payload = {"accountId": accounts[0], "productId": self.f["utility_product"],
                   "journalId": self.f["purchase_journal"], "month": self.day[:7] + "-01",
                   "date": self.day, "due": due, "reference": "QA-FACTORY-UTILITY", "net": "500"}
        bill = write("bill", payload)
        self.case.assertEqual(write("bill", payload)["id"], bill["id"])
        post = {"billId": bill["id"], "reference": payload["reference"], "date": self.day,
                "due": due, "total": "500"}
        self.case.assertEqual(write("post", post)["total"], 500)
        payment = {"billId": bill["id"], "amount": "200", "reference": "QA-FACTORY-UTILITY-PART",
                   "date": self.day, "methodId": self.f["outbound"]}
        self.case.assertEqual(write("payment", payment)["outstanding"], 300)
        self.case.assertEqual(write("payment", payment)["outstanding"], 300)
        fresh = self.session("buyer")
        reopened = self.get(fresh, "/sat/api/expenses/bill/" + str(bill["id"]))
        self.case.assertEqual((reopened["outstanding"], len(reopened["payments"]), reopened["due"]), (300, 1, due))
        self.case.assertEqual(self.session("denied").request("/sat/api/expenses/options")[0], 403)

    def salary(self):
        root = "/sat/api/employees/wages/intent"
        def request(action, **payload):
            hr = self.session("hr")
            options = self.get(hr, root)
            key = str(uuid4())
            envelope = {"request_key": key, "account_scope": options["scope"]}
            data = {name: str(value) for name, value in payload.items()}
            staged = self.post(hr, root + "/stage", dict(envelope, csrf_token=options["csrf"], action=action,
                                                       employee_id=str(self.employee), **data))
            self.case.assertEqual(staged["intent"]["state"], "pending")
            fresh = self.session("hr")
            recovered = self.get(fresh, root, key=key)
            self.case.assertEqual(recovered["intent"]["key"], key)
            commit = dict(envelope, csrf_token=recovered["csrf"])
            result = self.post(fresh, root + "/commit", commit)["intent"]
            self.case.assertEqual(result["state"], "done", result)
            self.case.assertEqual(self.post(fresh, root + "/commit", commit)["intent"]["receiptId"], result["receiptId"])
            return result["receiptId"]

        wage = request("record", kind="wage", day=self.day, base="1000", overtime="150", overtime_hours="2")
        advance = request("record", kind="advance", day=self.day, advance="200", reference="QA-FACTORY-ADV")
        settlement = request("record", kind="settlement", day=self.day, wage_id=wage, advance_id=advance,
                             payment="600", deduction="200", reference="QA-FACTORY-SALARY")
        for kind, record, amount in (("advance", advance, 200), ("settlement", settlement, 600)):
            # Native accounting must be posted independently before HR matches it.
            payment = self.rpc("account.payment", "create", [{
                "partner_id": self.f["contact"], "partner_type": "supplier", "payment_type": "outbound",
                "journal_id": self.f["journal"], "payment_method_line_id": self.f["outbound"],
                "amount": amount, "date": self.day,
            }])
            self.rpc("account.payment", "action_post", [[payment]], expect_void=True)
            posted, = self.rpc("account.payment", "read", [[payment]], fields=["state", "move_id", "amount"])
            self.case.assertEqual((posted["state"], posted["amount"]), ("paid", amount))
            self.case.assertTrue(posted["move_id"])
            move, = self.rpc("account.move", "read", [[posted["move_id"][0]]], fields=["state"])
            self.case.assertEqual(move["state"], "posted")
            request("verify", kind=kind, record_id=record, payment_id=payment)
        fresh = self.session("hr")
        report = self.get(fresh, "/sat/api/employees/wages", employee_id=self.employee, start=self.day, end=self.day)
        self.case.assertEqual((report["outstanding"], report["wages"][0]["gross"]), (35000, 115000))
        self.case.assertEqual((report["advances"][0]["remaining"], report["advances"][0]["accounting"]), (0, "verified"))
        self.case.assertEqual((report["settlements"][0]["paid"], report["settlements"][0]["accounting"]), (60000, "verified"))
        self.case.assertEqual((report["unmatchedAdvances"], report["unmatchedPayments"]), (0, 0))
        self.case.assertEqual(self.session("buyer").request("/sat/api/employees/wages")[0], 403)

    def finish(self, order, batch, operator, stock, worker):
        self.return_goods(order, operator, stock)
        self.utility()
        self.salary()
        hr = self.session("hr")
        options = self.get(hr, "/sat/api/employees", day=self.day)
        departed = self.post(hr, "/sat/api/employees/attendance", {
            "csrf_token": options["csrf"], "scope": options["scope"], "request_key": str(uuid4()),
            "employee_id": str(self.employee), "attendance_id": str(self.attendance), "action": "departure",
        })
        self.case.assertTrue(departed["departure"])
        hr = self.session("hr")
        report = self.get(hr, "/sat/api/employees/attendance-history", start=self.day, end=self.day)
        row, = report["rows"]
        self.case.assertEqual(row["id"], self.attendance)
        self.case.assertTrue(row["departure"])
        sales = self.get(self.sales("manager"), "/sat/api/sales/history", day=self.day)
        self.case.assertIn(order, [row["id"] for row in sales["rows"]])
        production = self.get(worker, "/sat/api/production/history", day=self.day)
        self.case.assertEqual(production["count"], 2)
        self.case.assertIn(batch, [row["id"] for row in production["rows"]])
        buyer = self.session("buyer")
        materials = self.get(buyer, "/sat/api/purchasing/material-history", warehouse_id=self.f["warehouse"], day=self.day)
        self.case.assertEqual(sorted(row["quantity"] for row in materials["rows"]), [700, 1010, 2000])
        expenses = self.get(buyer, "/sat/api/expenses/history", day=self.day)
        self.case.assertEqual(sorted(row["outstanding"] for row in expenses["rows"]), [300, 2500])
        payments = self.get(buyer, "/sat/api/expenses/payment-report", day=self.day)
        self.case.assertIn("QA-FACTORY-UTILITY-PART", [row["reference"] for row in payments["rows"]])
        print("Full factory-day HTTP journey passed; native restart audit required")
