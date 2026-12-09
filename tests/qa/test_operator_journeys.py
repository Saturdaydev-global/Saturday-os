"""Actual React operator forms on a separate synthetic factory, not the race fixture."""
import json
import os
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright


class OperatorJourneys(unittest.TestCase):
    def test_production_billing_desktop_mobile(self):
        self.assertEqual(os.environ.get("SAT_QA_DISPOSABLE"), "1")
        self.assertEqual(os.environ.get("SAT_QA_FACTORY_PREFIX"), "qa_operator")
        origin = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        self.assertIn(urlparse(origin).hostname, ("localhost", "127.0.0.1", "::1"))
        f = json.loads(Path(os.environ["SAT_QA_FACTORY_FIXTURE"]).read_text())
        password = os.environ["SAT_QA_PASSWORD"]
        today = datetime.now(ZoneInfo("Asia/Colombo")).date().isoformat()

        def auth(context, role):
            result = context.request.post("/web/session/authenticate", data={
                "jsonrpc": "2.0", "method": "call", "id": 1,
                "params": {"db": "saturday", "login": "qa_operator_" + role, "password": password},
            })
            self.assertTrue(result.json().get("result", {}).get("uid"), result.text())

        def stock(context, expected):
            response = context.request.get("/sat/api/stock", params={
                "template_id": f["template"], "warehouse_id": f["warehouse"]})
            self.assertEqual(response.status, 200, response.text())
            row = response.json()["rows"][0]
            self.assertEqual((row["onHand"], row["available"]), expected)

        def capture(page, name):
            evidence = Path("browser-evidence")
            evidence.mkdir(exist_ok=True)
            page.screenshot(path=str(evidence / f"{name}-{page.viewport_size['width']}.png"), full_page=True)

        def form(page):
            page.goto("/sat/?production=1")
            expect(page.get_by_role("heading", name="Production", exact=True)).to_be_visible()
            page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(f["warehouse"]))
            page.get_by_role("combobox", name="Product family", exact=True).select_option(str(f["template"]))
            page.get_by_role("combobox", name="Variant", exact=True).select_option(str(f["finished"]))
            page.get_by_role("combobox", name="Responsible employee").select_option(str(f["employee"]))
            page.get_by_label("Produced pieces", exact=True).fill("40")
            page.get_by_label("Rejected pieces", exact=True).fill("2")
            page.get_by_label("Damaged pieces", exact=True).fill("1")
            page.get_by_role("spinbutton", name=re.compile("QA Factory Cement")).fill("41")

        def sale_form(page, customer_name=None, qty="4"):
            if customer_name:
                page.get_by_role("button", name="New customer", exact=True).click()
                page.get_by_label("Customer name", exact=True).fill(customer_name)
            else:
                page.get_by_role("combobox", name="Customer", exact=True).select_option(str(f["customer"]))
            page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(f["warehouse"]))
            page.get_by_role("combobox", name="Product", exact=True).select_option(str(f["template"]))
            page.get_by_role("combobox", name="Variant", exact=True).select_option(str(f["finished"]))
            page.get_by_label("Quantity", exact=True).fill(qty)

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                for index, viewport in enumerate(({"width": 1280, "height": 800}, {"width": 390, "height": 844})):
                    with self.subTest(viewport=viewport), tempfile.TemporaryDirectory() as profile:
                        device = dict(base_url=origin, service_workers="block", viewport=viewport,
                                      is_mobile=index == 1, has_touch=index == 1, accept_downloads=True)
                        worker = pw.chromium.launch_persistent_context(profile, **device)
                        try:
                            auth(worker, "worker")
                            page = worker.pages[0]
                            form(page)
                            capture(page, "production-entry")
                            if index == 0:
                                def lost(route):
                                    response = route.fetch()
                                    self.assertEqual(response.status, 200, response.text())
                                    route.abort()
                                page.route("**/sat/api/production/record", lost)
                                page.get_by_role("button", name="Record production", exact=True).click()
                                expect(page.get_by_role("alert")).to_be_visible()
                                worker.close()
                                worker = pw.chromium.launch_persistent_context(profile, **device)
                                auth(worker, "worker")
                                page = worker.pages[0]
                                page.goto("/sat/?production=1")
                                expect(page.get_by_role("button", name="Retry entry")).to_be_enabled()
                                page.get_by_role("button", name="Retry entry").click()
                            else:
                                page.get_by_role("button", name="Record production", exact=True).click()
                            expect(page.get_by_role("status").filter(has_text=re.compile("Batch .* recorded"))).to_be_visible()
                            batches = worker.request.get("/sat/api/production/history", params={"day": today}).json()["rows"]
                            self.assertEqual(len(batches), index + 1)
                            batch = batches[0]
                            self.assertEqual((batch["produced"], batch["rejected"], batch["damaged"], batch["saleable"]), (40, 2, 1, 0))
                            expect(page.get_by_role("button", name="Release quality")).to_have_count(0)
                            stock(worker, (index * 30, index * 30))
                        finally:
                            worker.close()

                        manager = browser.new_context(**device)
                        try:
                            auth(manager, "manager")
                            page = manager.new_page()
                            page.goto("/sat/?production=1")
                            page.get_by_label("Production report date", exact=True).fill(today)
                            row = page.get_by_role("row").filter(has_text=batch["name"])
                            row.get_by_role("button", name="Release quality").click()
                            expect(row.get_by_text("Released", exact=True)).to_be_visible()
                            capture(page, "production-release")
                            row.get_by_role("spinbutton", name="Post-release damage for " + batch["name"]).fill("3")
                            page.once("dialog", lambda d: d.accept())
                            row.get_by_role("button", name="Record damage").click()
                            expect(page.get_by_role("status").filter(has_text="Damage recorded for")).to_be_visible()
                            capture(page, "production-damage")
                            stock(manager, (index * 30 + 34, index * 30 + 34))
                        finally:
                            manager.close()

                        sales = browser.new_context(**device)
                        try:
                            auth(sales, "sales_a")
                            page = sales.new_page()
                            page.goto("/sat/?view=sales")
                            expect(page.get_by_role("heading", name="Sales & billing", exact=True)).to_be_visible()
                            customer = "QA Browser Customer " + str(index)
                            sale_form(page, customer_name=customer)
                            capture(page, "sales-entry")
                            expect(page.get_by_label("Unit price (LKR)", exact=True)).to_have_attribute("readonly", "")
                            page.get_by_role("button", name="Generate Bill").click()
                            expect(page.get_by_role("heading", name=re.compile(customer))).to_be_visible()
                            expect(page.locator(".sales-state")).to_have_text("reserved / not paid")
                            stock(sales, (index * 30 + 34, index * 30 + 30))
                            frame = page.get_by_title("Posted invoice")
                            expect(frame).to_be_visible()
                            capture(page, "native-invoice")
                            preview = page.get_by_role("link", name="Open / print PDF")
                            url = preview.get_attribute("href")
                            response = sales.request.get(url)
                            self.assertEqual(response.status, 200, response.text()[:100] if response.status != 200 else "")
                            self.assertIn("application/pdf", response.headers["content-type"])
                            self.assertTrue(response.body().startswith(b"%PDF-"))
                            with page.expect_download() as download:
                                page.get_by_role("link", name="Download PDF").click()
                            self.assertTrue(Path(download.value.path()).read_bytes().startswith(b"%PDF-"))
                            for amount, ref, outstanding in [("150", "PART", 250), ("250", "FINAL", 0)]:
                                page.get_by_label("Payment amount (LKR)", exact=True).fill(amount)
                                page.get_by_role("combobox", name="Payment method", exact=True).select_option(str(f["inbound"]))
                                reference = f"QA-{index}-{ref}"
                                page.get_by_label("Reference / cheque number", exact=True).fill(reference)
                                page.get_by_role("button", name="Record payment", exact=True).click()
                                expect(page.get_by_role("row").filter(has_text=reference)).to_be_visible()
                                order_id = int(url.rsplit("/", 1)[-1])
                                bill = sales.request.get("/sat/api/sales/order/" + str(order_id)).json()
                                self.assertEqual(bill["outstanding"], outstanding)
                            page.once("dialog", lambda d: d.accept())
                            page.get_by_role("button", name="Dispatch", exact=True).click()
                            expect(page.locator(".sales-state")).to_contain_text("dispatched")
                            capture(page, "sales-dispatch")
                            expect(page.get_by_role("button", name="Correct full order")).to_have_count(0)
                            stock(sales, (index * 30 + 30, index * 30 + 30))
                            page.get_by_role("button", name="New bill", exact=True).click()
                            sale_form(page, qty="2")
                            page.get_by_role("button", name="Generate Bill").click()
                            expect(page.locator(".sales-state")).to_have_text("reserved / not paid")
                            page.once("dialog", lambda d: d.accept())
                            page.get_by_role("button", name="Cancel order").click()
                            expect(page.locator(".sales-state")).to_contain_text("cancelled")
                            stock(sales, (index * 30 + 30, index * 30 + 30))
                            page.get_by_label("Order date (Sri Lanka)", exact=True).fill(today)
                            expect(page.get_by_role("row").filter(has_text=customer)).to_be_visible()
                        finally:
                            sales.close()
                        # On the mobile run, a manager reverses that paid and dispatched order.
                        if index == 1:
                            supervisor = browser.new_context(**device)
                            try:
                                auth(supervisor, "sales_b")
                                page = supervisor.new_page()
                                page.goto("/sat/?view=sales")
                                row = page.get_by_role("row").filter(has_text=customer)
                                row.get_by_role("button", name="Open", exact=True).click()
                                page.get_by_label("Correction reason").fill("Synthetic saleable return")
                                page.get_by_label("All goods physically returned in saleable condition").check()
                                page.once("dialog", lambda d: d.accept())
                                page.get_by_role("button", name="Correct full order").click()
                                expect(page.locator(".sales-state")).to_contain_text("returned")
                                capture(page, "sales-correction")
                                expect(page.get_by_text(re.compile("Remaining customer credit"))).to_be_visible()
                                stock(supervisor, (64, 64))
                            finally:
                                supervisor.close()
                print("Desktop and mobile operator journeys passed")
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
