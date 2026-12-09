"""Independent browser/API acceptance against a seeded, real Odoo instance."""
import json
import os
import re
import unittest
from pathlib import Path
from time import perf_counter
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

from deployment.qa_server import unavailable_server, compose, ORIGIN


class StockAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("SAT_QA_DISPOSABLE") != "1":
            raise RuntimeError("Use only a disposable QA database")
        cls.url = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        if urlparse(cls.url).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Use a local disposable server or local port forwarding")
        cls.fixture = json.loads(Path(os.environ["SAT_QA_FIXTURE"]).read_text())
        cls.password = os.environ["SAT_QA_PASSWORD"]
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch(
            executable_path=os.environ.get("SAT_QA_CHROMIUM") or None
        )
        cls.addClassCleanup(cls.browser.close)

    def context(self, login=None, **options):
        context = self.browser.new_context(base_url=self.url, **options)
        self.addCleanup(context.close)
        if login:
            response = context.request.post("/web/session/authenticate", data={
                "jsonrpc": "2.0", "method": "call",
                "params": {"db": "saturday", "login": login, "password": self.password},
                "id": 1,
            })
            self.assertEqual(response.status, 200)
            self.assertTrue(response.json().get("result", {}).get("uid"),
                            "Odoo authentication failed")
        return context

    def stock(self, context, **params):
        f = self.fixture
        return context.request.get("/sat/api/stock", params={
            "template_id": f["template"], "warehouse_id": f["warehouse"],
            "values": f'{f["small"]},{f["red"]},{f["type"]}',
            **params,
        })

    def assert_stock(self, context):
        response = self.stock(context)
        self.assertEqual(response.status, 200)
        self.assertIn("no-store", response.headers.get("cache-control", ""))
        data = response.json()
        self.assertEqual(data["count"], 1)
        row = data["rows"][0]
        self.assertEqual((row["id"], row["onHand"], row["reserved"], row["available"]),
                         (self.fixture["variant"], 100, 25, 75))

    def open_stock(self, context):
        page = context.new_page()
        page.goto("/sat/")
        expect(page.get_by_role("heading", name="Stock finder")).to_be_visible()
        page.get_by_role("combobox", name="Product", exact=True).select_option(str(self.fixture["template"]))
        page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(self.fixture["warehouse"]))
        page.get_by_role("combobox", name="QA Size", exact=True).select_option(label="4×4")
        page.get_by_role("combobox", name="QA Colour", exact=True).select_option(label="Red")
        page.get_by_role("combobox", name="QA Type", exact=True).select_option(label="Plain")
        expect(page.get_by_role("row").filter(has_text="QA-RED-100")).to_be_visible()
        expect(page.get_by_text("Available stock", exact=True)).to_be_visible()
        return page

    def test_rel01_update_preserves_current_page(self):
        project = os.environ.get("COMPOSE_PROJECT_NAME")
        self.assertEqual(self.url, ORIGIN)
        self.assertIn(project, {"sat-ci", "saturday-independent-qa"})
        self.assertEqual(compose(project, "port", "odoo", "8069"), "127.0.0.1:8069")
        context = self.context("qa_stock")
        page = self.open_stock(context)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        expect(page.get_by_role("button", name="Reload when ready")).to_have_count(0)
        quantity = page.get_by_label("Required quantity")
        quantity.fill("75")
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
        self.assertEqual(page.evaluate("caches.keys()"), [])
        response = context.request.get("/sat/sw.js")
        self.assertRegex(response.text(), r"// build: [0-9a-f]{64}")
        manifest_url = page.locator('link[rel="manifest"]').get_attribute("href")
        manifest = context.request.get(manifest_url).json()
        self.assertEqual((manifest["id"], manifest["scope"], manifest["start_url"]), ("/sat/", "/sat/", "/sat/"))
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual({icon["sizes"] for icon in manifest["icons"]}, {"192x192", "512x512"})
        for icon in manifest["icons"]:
            image = context.request.get(icon["src"])
            self.assertEqual(image.status, 200)
            self.assertEqual(image.body()[:8], b"\x89PNG\r\n\x1a\n")

        # Change only the worker served by the explicitly disposable container,
        # then restore its exact original bytes even if an assertion fails.
        worker = "/mnt/extra-addons/saturday_ops/static/app/sw.js"
        original = compose(project, "exec", "-T", "odoo", "python3", "-c",
                           f"import base64; print(base64.b64encode(open({worker!r}, 'rb').read()).decode())")
        try:
            compose(project, "exec", "-T", "odoo", "python3", "-c",
                    f"with open({worker!r}, 'ab') as f: f.write(b'\\n// synthetic QA update\\n')")
            page.evaluate("navigator.serviceWorker.ready.then(r => r.update())")
            expect(page.get_by_role("button", name="Reload when ready")).to_be_visible(timeout=15000)
            expect(quantity).to_have_value("75")
            page.once("dialog", lambda dialog: dialog.dismiss())
            page.get_by_role("button", name="Reload when ready").click()
            expect(quantity).to_have_value("75")
            expect(page.get_by_role("button", name="Reload when ready")).to_be_visible()
            self.assertEqual(page.evaluate("caches.keys()"), [])
        finally:
            compose(project, "exec", "-T", "odoo", "python3", "-c",
                    f"import base64; open({worker!r}, 'wb').write(base64.b64decode({original!r}))")
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="Reload when ready").click()
        expect(page.get_by_role("heading", name="Stock finder")).to_be_visible()
        self.assert_stock(context)

    def test_st01_st02_real_api_and_read_only(self):
        context = self.context("qa_stock")
        self.assert_stock(context)
        f = self.fixture
        zero = self.stock(context, values=f'{f["large"]},{f["red"]},{f["type"]}')
        self.assertEqual(zero.status, 200)
        self.assertEqual(zero.json()["count"], 1)
        self.assertEqual(zero.json()["rows"][0]["available"], 0)
        absent = self.stock(context, values=f'{f["large"]},{f["black"]},{f["type"]}')
        self.assertEqual(absent.status, 200)
        self.assertEqual(absent.json()["rows"], [])
        self.assertEqual(absent.json()["count"], 0)
        for params in [
            {"page": "0"}, {"page": "10001"}, {"page": "1.5"},
            {"template_id": "0"}, {"warehouse_id": "-1"},
            {"values": "abc"}, {"values": "1,,2"},
            {"values": f'{f["small"]},{f["large"]}'},
        ]:
            with self.subTest(params=params):
                self.assertEqual(self.stock(context, **params).status, 400)
        self.assert_stock(context)

    def test_st04_access_control(self):
        anonymous = self.context()
        response = self.stock(anonymous)
        self.assertFalse(response.ok and "application/json" in
                         response.headers.get("content-type", ""), "Anonymous stock disclosure")
        denied = self.context("qa_denied")
        for path in ["/sat/api/catalog", "/sat/api/attributes",
                     "/sat/api/stock"]:
            response = denied.request.get(path, params={
                "template_id": self.fixture["template"],
                "warehouse_id": self.fixture["warehouse"],
            })
            self.assertEqual(response.status, 403)
        allowed = self.context("qa_stock")
        navigation = allowed.request.get("/sat/api/navigation").json()
        self.assertTrue(navigation["stock"])
        self.assertFalse(navigation["production"])
        self.assertFalse(navigation["sales"])
        self.assertFalse(navigation["salary"])
        self.assertFalse(navigation["directory"])
        self.assertFalse(navigation["attendanceHistory"])
        self.assertEqual(self.stock(allowed, template_id=self.fixture["foreign_template"]).status, 404)
        self.assertEqual(self.stock(allowed, warehouse_id=self.fixture["foreign_warehouse"]).status, 404)
        catalog = allowed.request.get("/sat/api/catalog").json()
        self.assertNotIn(self.fixture["foreign_template"], [x["id"] for x in catalog["templates"]])
        self.assertNotIn(self.fixture["foreign_warehouse"], [x["id"] for x in catalog["warehouses"]])

    def test_st02_ui_boundaries_and_filter_changes(self):
        context = self.context("qa_stock")
        page = self.open_stock(context)
        quantity = page.get_by_label("Required quantity")
        page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(self.fixture["warehouse"]))
        expect(page.get_by_text("Available stock", exact=True)).to_be_visible()
        for value, message in [("75", "Enough stock"), ("76", "Not enough stock")]:
            quantity.fill(value)
            expect(page.get_by_text(message, exact=True)).to_be_visible()
        for value in ["0", "-1", "1.5", "9007199254740992", ""]:
            quantity.fill(value)
            expect(page.get_by_text("Enough stock", exact=True)).to_have_count(0)
            expect(page.get_by_text("Not enough stock", exact=True)).to_have_count(0)
            if value:
                expect(quantity).to_have_attribute("aria-invalid", "true")
                expect(page.get_by_text("Enter a positive whole number of pieces, or leave quantity empty.")).to_be_visible()
            else:
                expect(page.locator("#stock-quantity-error")).to_have_count(0)
        quantity.fill("1")
        expect(page.locator("#stock-quantity-error")).to_have_count(0)
        page.get_by_role("combobox", name="QA Size", exact=True).select_option(label="4×8")
        expect(page.get_by_role("row").filter(has_text="QA-RED-ZERO")).to_be_visible()
        expect(page.get_by_role("row").filter(has_text="QA-RED-100")).to_have_count(0)
        expect(page.get_by_text("Not enough stock", exact=True)).to_be_visible()
        page.get_by_role("combobox", name="QA Colour", exact=True).select_option(label="Black")
        expect(page.get_by_text("No matching products.")).to_be_visible()
        self.assert_stock(context)

    def test_st04_offline_without_manual_refresh(self):
        context = self.context("qa_stock")
        page = self.open_stock(context)
        page.get_by_label("Required quantity").fill("75")
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
        context.set_offline(True)
        # Stale results must be explicitly marked offline without operator intervention.
        expect(page.get_by_text(re.compile(r"offline|no connection|not connected", re.I))
               .first).to_be_visible(timeout=5000)
        expect(page.get_by_text("Enough stock", exact=True)).not_to_be_visible()
        expect(page.get_by_role("button", name="Refresh")).to_be_disabled()
        context.set_offline(False)
        expect(page.get_by_label("Required quantity")).to_have_value("75")
        expect(page.get_by_role("combobox", name="Product", exact=True)).to_have_value(str(self.fixture["template"]))
        expect(page.get_by_role("row").filter(has_text="QA-RED-100")).to_be_visible()
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()

    def test_st04_refresh_failure_and_recovery(self):
        context = self.context("qa_stock", service_workers="block")
        page = self.open_stock(context)
        # Server-path failure while the browser still reports online.
        page.route("**/sat/api/stock?**", lambda route: route.abort())
        page.get_by_label("Required quantity").fill("75")
        expect(page.get_by_text("Available stock", exact=True)).not_to_be_visible()
        expect(page.get_by_role("alert")).to_be_visible()
        expect(page.get_by_text("Available stock", exact=True)).not_to_be_visible()
        page.unroute("**/sat/api/stock?**")
        page.get_by_role("button", name="Refresh").click()
        expect(page.get_by_role("row").filter(has_text="QA-RED-100")).to_be_visible()
        self.assert_stock(context)

    def test_st04_session_revocation_hides_previous_answer(self):
        context = self.context("qa_stock", service_workers="block")
        page = self.open_stock(context)
        page.get_by_label("Required quantity").fill("75")
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
        response = context.request.post("/web/session/destroy", data={
            "jsonrpc": "2.0", "method": "call", "params": {}, "id": 2,
        })
        self.assertEqual(response.status, 200)
        self.assertNotIn("error", response.json())
        denied = self.stock(context)
        self.assertFalse(denied.ok and "application/json" in
                         denied.headers.get("content-type", ""))
        page.get_by_role("button", name="Refresh").click()
        expect(page.get_by_text("Enough stock", exact=True)).to_have_count(0)
        expect(page.get_by_text("Available stock", exact=True)).to_have_count(0)
        expect(page.get_by_role("alert")).to_be_visible()
        expect(page.get_by_text("Enough stock", exact=True)).to_have_count(0)
        fresh = self.context("qa_stock")
        self.assert_stock(fresh)

    def test_st04_idle_expiry_and_refresh(self):
        context = self.context("qa_stock")
        page = self.open_stock(context)
        page.get_by_label("Required quantity").fill("75")
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
        expect(page.get_by_text("Stock check expired. Refresh to check current stock.")).to_be_visible(timeout=35000)
        expect(page.get_by_text("Enough stock", exact=True)).not_to_be_visible()
        expect(page.get_by_text("Available stock", exact=True)).not_to_be_visible()
        page.get_by_role("button", name="Refresh").click()
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()

    def test_ui01_mobile_and_keyboard(self):
        context = self.context("qa_stock", viewport={"width": 390, "height": 844},
                               is_mobile=True, has_touch=True)
        page = self.open_stock(context)
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        for label in ["Product", "Warehouse", "QA Size", "QA Colour", "QA Type"]:
            expect(page.get_by_role("combobox", name=label, exact=True)).to_be_visible()
        expect(page.get_by_label("Required quantity", exact=True)).to_be_visible()
        page.get_by_label("Required quantity").focus()
        page.keyboard.type("75")
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
        page.keyboard.press("Tab")
        self.assertTrue(page.evaluate("document.activeElement !== document.body"))

    def test_rel01_service_worker_offline_navigation(self):
        context = self.context("qa_stock")
        page = self.open_stock(context)
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        manifest = page.locator('link[rel="manifest"]')
        expect(manifest).to_have_count(1)
        with unavailable_server(self.url):
            self.assertTrue(page.evaluate("navigator.onLine"))
            page.get_by_role("button", name="Refresh").click()
            expect(page.get_by_text("Available stock", exact=True)).to_have_count(0)
            expect(page.get_by_text(re.compile(r"Could not reach the business server|Business server did not respond|Could not load data"))).to_be_visible(timeout=15000)
            page.reload()
            expect(page.get_by_role("heading", name="No connection")).to_be_visible()
            expect(page.get_by_text("Available stock", exact=True)).to_have_count(0)
            for path in ("/sat/employees", "/sat/employees/directory",
                         "/sat/employees/attendance-history", "/sat/employees/wages", "/sat/"):
                page.goto(path)
                expect(page.get_by_role("heading", name="No connection")).to_be_visible()
                expect(page.get_by_role("button", name="Try again")).to_be_visible()
                expect(page.get_by_text("Available stock", exact=True)).to_have_count(0)
        page.get_by_role("button", name="Try again").click()
        expect(page.get_by_role("heading", name="Stock finder")).to_be_visible()

    def test_dashboard_role_scope_and_responsive_offline(self):
        denied = self.context("qa_denied")
        self.assertEqual(denied.request.get("/sat/api/dashboard").status, 403)
        self.assertEqual(denied.request.get("/sat/?view=dashboard").status, 403)
        allowed = self.context("qa_stock", viewport={"width": 1280, "height": 800})
        response = allowed.request.get("/sat/api/dashboard")
        self.assertEqual(response.status, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        data = response.json()
        self.assertEqual(data["metrics"], {})
        self.assertIn("QA Receiving Dolomite", [row["name"] for row in data["materials"]["rows"]])
        self.assertNotIn("QA Buying Cement", [row["name"] for row in data["materials"]["rows"]])
        self.assertEqual(allowed.request.get("/sat/?view=sales").status, 403)
        self.assertEqual(allowed.request.get("/sat/?production=1").status, 403)
        page = allowed.new_page()
        page.goto("/sat/")
        expect(page.get_by_role("heading", name="Stock finder")).to_be_visible()
        page.get_by_role("link", name="Dashboard", exact=True).click()
        expect(page.get_by_role("heading", name="Operational dashboard")).to_be_visible()
        expect(page.get_by_role("row").filter(has_text="QA Receiving Dolomite")).to_be_visible()
        evidence = Path("browser-evidence")
        evidence.mkdir(exist_ok=True)
        for width, height in ((1280, 800), (768, 1024), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(evidence / f"dashboard-stock-{width}.png"), full_page=True)
        allowed.set_offline(True)
        expect(page.get_by_text("Operational figures are unavailable offline.")).to_be_visible()
        expect(page.get_by_role("row").filter(has_text="QA Receiving Dolomite")).to_have_count(0)
        allowed.set_offline(False)
        expect(page.get_by_role("row").filter(has_text="QA Receiving Dolomite")).to_be_visible()
        page.get_by_role("link", name="Check finished stock").click()
        expect(page.get_by_role("heading", name="Stock finder")).to_be_visible()
        attendance = self.context("qa_attendance")
        summary = attendance.request.get("/sat/api/dashboard").json()
        self.assertEqual(set(summary["metrics"]), {"attendance"})
        self.assertNotIn("materials", summary)
        self.assertEqual(attendance.request.get("/sat/?view=dashboard").status, 200)
        finance = self.context("qa_buying_finance")
        self.assertEqual(finance.request.get("/sat/api/dashboard").json()["metrics"], {})
        manager = self.context("qa_buying_manager")
        manager_summary = manager.request.get("/sat/api/dashboard").json()
        self.assertIn("invoices", manager_summary["metrics"])
        self.assertIn("utilities", manager_summary["metrics"])
        self.assertNotIn("attendance", manager_summary["metrics"])
        self.assertIn("QA Buying Cement", [row["name"] for row in manager_summary["materials"]["rows"]])
        self.assertNotIn("QA Receiving Dolomite", [row["name"] for row in manager_summary["materials"]["rows"]])

    def test_purchasing_stock_expiry_offline_and_shell(self):
        context = self.context("qa_receiving", viewport={"width": 1280, "height": 800},
                               service_workers="block")
        page = context.new_page()
        page.clock.install()
        page.goto("/sat/?area=purchasing")
        table = page.get_by_role("table", name="Raw materials", exact=True)
        expect(table).to_be_visible()
        supplier = page.get_by_role("combobox", name="Supplier", exact=True)
        expect(supplier).to_be_visible()
        expect(supplier).to_be_enabled()
        self.assertEqual(page.locator(".shell>aside").evaluate("e => getComputedStyle(e).position"), "sticky")
        self.assertEqual(page.get_by_role("combobox", name="Warehouse", exact=True)
                         .evaluate("e => getComputedStyle(e).appearance"), "none")
        skip = page.get_by_role("link", name="Skip to content")
        skip.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("main")).to_be_focused()
        region = page.get_by_role("region", name="Raw materials table")
        region.focus()
        expect(region).to_be_focused()
        self.assertGreaterEqual(region.evaluate("e => parseFloat(getComputedStyle(e).outlineWidth)"), 2)
        evidence = Path("browser-evidence")
        evidence.mkdir(exist_ok=True)
        for width, height in ((1280, 800), (768, 1024), (390, 844), (320, 800)):
            page.set_viewport_size({"width": width, "height": height})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(evidence / f"purchasing-shell-{width}.png"), full_page=True)
        page.clock.fast_forward(31000)
        expect(table).to_have_count(0)
        expect(page.get_by_text("Raw material stock expired.", exact=False)).to_be_visible()
        page.get_by_role("button", name="Refresh", exact=True).click()
        expect(table).to_be_visible()
        context.set_offline(True)
        expect(table).to_have_count(0)
        expect(page.get_by_text("Raw material quantities are unavailable offline.")).to_be_visible()
        expect(supplier).to_be_disabled()
        context.set_offline(False)
        expect(table).to_be_visible()
        expect(supplier).to_be_enabled()
        page.route("**/sat/api/purchasing?**", lambda route: route.abort())
        page.get_by_role("button", name="Refresh", exact=True).click()
        expect(table).to_have_count(0)
        expect(page.get_by_text("Could not reach the business server.", exact=False)).to_be_visible()
        page.unroute("**/sat/api/purchasing?**")
        page.get_by_role("button", name="Refresh", exact=True).click()
        expect(table).to_be_visible()

    def test_stock_api_latency_sample(self):
        context = self.context("qa_stock")
        samples = []
        for _ in range(10):
            start = perf_counter()
            self.assert_stock(context)
            samples.append(round((perf_counter() - start) * 1000, 1))
        print("Stock API sequential latency (ms; not a load benchmark):", sorted(samples))


if __name__ == "__main__":
    unittest.main(verbosity=2)
