"""Independent browser recovery against committed native attendance."""
import os
import tempfile
import unittest
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


class AttendanceAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("SAT_QA_DISPOSABLE") != "1":
            raise RuntimeError("Disposable QA database required")
        cls.url = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        if urlparse(cls.url).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise RuntimeError("Local QA only")
        cls.password = os.environ["SAT_QA_PASSWORD"]

    def authenticate(self, context, login="qa_attendance"):
        result = context.request.post("/web/session/authenticate", data={
            "jsonrpc": "2.0", "method": "call", "id": 1,
            "params": {"db": "saturday", "login": login, "password": self.password},
        })
        self.assertEqual(result.status, 200)
        self.assertTrue(result.json().get("result", {}).get("uid"))

    def history(self, context, name):
        result = context.request.get("/sat/api/employees", params={"query": name})
        self.assertEqual(result.status, 200, result.text())
        body = result.json()
        self.assertEqual(len(body["rows"]), 1)
        return body

    def journey(self, mobile):
        name = "QA Attendance " + ("Mobile" if mobile else "Desktop")
        viewport = {"width": 390, "height": 844} if mobile else {"width": 1280, "height": 800}
        with tempfile.TemporaryDirectory() as profile, sync_playwright() as pw:
            def open_context():
                return pw.chromium.launch_persistent_context(
                    profile, base_url=self.url, viewport=viewport,
                    is_mobile=mobile, has_touch=mobile, service_workers="block",
                    executable_path=os.environ.get("SAT_QA_CHROMIUM") or None)

            def open_page(context):
                self.authenticate(context)
                page = context.pages[0]
                page.goto("/sat/employees")
                page.get_by_label("Search employee").fill(name)
                return page

            context = open_context()
            try:
                page = open_page(context)
                arrival = page.get_by_role("button", name="Record arrival for " + name)
                expect(arrival).to_be_enabled()
                context.set_offline(True)
                expect(arrival).to_be_disabled()
                context.set_offline(False)
                expect(arrival).to_be_enabled()

                def lost_response(route):
                    response = route.fetch()
                    self.assertEqual(response.status, 200, response.text())
                    route.abort()

                page.route("**/sat/api/employees/attendance", lost_response)
                arrival.click()
                expect(page.get_by_role("button", name="Retry attendance")).to_be_enabled()
                expect(page.get_by_role("alert")).to_be_visible()
                body = self.history(context, name)
                self.assertEqual(len(body["history"]), 1)
                attendance_id = body["history"][0]["id"]
                self.assertEqual(body["rows"][0]["openId"], attendance_id)
            finally:
                context.close()

            context = open_context()
            try:
                page = open_page(context)
                retry = page.get_by_role("button", name="Retry attendance")
                expect(retry).to_be_enabled()
                retry.click()
                departure = page.get_by_role("button", name="Record departure for " + name)
                expect(departure).to_be_enabled()
                self.assertEqual(self.history(context, name)["rows"][0]["openId"], attendance_id)
                page.route("**/sat/api/employees/attendance", lost_response)
                departure.click()
                expect(retry).to_be_enabled()
                expect(page.get_by_role("alert")).to_be_visible()
                self.assertIsNone(self.history(context, name)["rows"][0]["openId"])
            finally:
                context.close()

            context = open_context()
            try:
                page = open_page(context)
                retry = page.get_by_role("button", name="Retry attendance")
                expect(retry).to_be_enabled()
                retry.click()
                expect(page.get_by_role("button", name="Record arrival for " + name)).to_be_enabled()
                body = self.history(context, name)
                self.assertEqual(len(body["history"]), 1)
                self.assertEqual(body["history"][0]["id"], attendance_id)
                self.assertTrue(body["history"][0]["departure"])
                self.assertIsNone(body["rows"][0]["openId"])
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                denied = context.request.get("/sat/api/employees/wages")
                self.assertEqual(denied.status, 403)
            finally:
                context.close()

    def test_desktop_restart(self):
        self.journey(False)

    def test_mobile_restart(self):
        self.journey(True)
