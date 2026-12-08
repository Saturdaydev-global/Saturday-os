"""Desktop and mobile HR journeys against committed native Odoo records."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


class HRAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("SAT_QA_DISPOSABLE") != "1":
            raise RuntimeError("Disposable QA only")
        cls.url = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        if urlparse(cls.url).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise RuntimeError("Local QA only")
        cls.fixtures = json.loads(Path(os.environ["SAT_QA_FIXTURE"]).read_text())["hr"]
        cls.password = os.environ["SAT_QA_PASSWORD"]
        cls.evidence = Path("browser-evidence")
        cls.evidence.mkdir(exist_ok=True)

    def rpc(self, context, path, params):
        result = context.request.post(path, data={"jsonrpc": "2.0", "method": "call", "id": 1, "params": params})
        self.assertEqual(result.status, 200, result.text())
        data = result.json()
        self.assertNotIn("error", data, str(data.get("error")))
        return data["result"]

    def model(self, context, model, method, args, **kwargs):
        return self.rpc(context, "/web/dataset/call_kw/" + model + "/" + method,
                        {"model": model, "method": method, "args": args, "kwargs": kwargs})

    def report(self, context, employee):
        response = context.request.get("/sat/api/employees/wages", params={"employee_id": employee})
        self.assertEqual(response.status, 200, response.text())
        return response.json()

    def screenshot(self, page, suffix, name):
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name)
        page.screenshot(path=str(self.evidence / f"hr-{suffix.lower()}-{name}.png"), full_page=True)

    def journey(self, suffix):
        mobile = suffix == "Mobile"
        worker = "QA Salary " + suffix
        f = self.fixtures[suffix]
        login = "qa_hr_" + suffix.lower()
        viewport = {"width": 390, "height": 844} if mobile else {"width": 1280, "height": 800}
        with tempfile.TemporaryDirectory() as profile, sync_playwright() as pw:
            def open_context():
                context = pw.chromium.launch_persistent_context(profile, base_url=self.url,
                    viewport=viewport, is_mobile=mobile, has_touch=mobile, service_workers="block",
                    executable_path=os.environ.get("SAT_QA_CHROMIUM") or None)
                self.assertTrue(self.rpc(context, "/web/session/authenticate",
                    {"db": "saturday", "login": login, "password": self.password})["uid"])
                return context

            def open_salary(context):
                page = context.pages[0]
                page.goto("/sat/employees/wages")
                expect(page.get_by_role("heading", name="Salary records", exact=True)).to_be_visible()
                expect(page.get_by_role("heading", name="Factory salary report")).to_be_visible()
                return page

            def select_worker(page):
                page.get_by_label("Search employee", exact=True).fill(worker)
                page.get_by_label("Employee", exact=True).select_option(label=worker)
                expect(page.get_by_role("heading", name="Recorded outstanding wages", exact=False)).to_be_visible()

            def save(page, button="Save record"):
                control = page.get_by_role("button", name=button, exact=True)
                expect(control).to_be_enabled()
                with page.expect_response(lambda r: r.url.endswith("/intent/commit") and r.request.method == "POST") as info:
                    control.click()
                response = info.value
                self.assertEqual(response.status, 200, response.text())
                self.assertEqual(response.json()["intent"]["state"], "done", response.text())
                expect(page.get_by_text("Last salary request confirmed:", exact=False)).to_be_visible()

            def lost(route):
                response = route.fetch()
                self.assertEqual(response.status, 200, response.text())
                route.abort()

            context = open_context()
            try:
                page = context.pages[0]
                page.goto("/sat/employees/directory")
                if mobile:
                    page.get_by_role("button", name="Menu", exact=True).click()
                nav = page.get_by_role("navigation", name="Main navigation")
                expect(nav.get_by_role("link", name="Salary records")).to_be_visible()
                expect(nav.get_by_role("link", name="Stock finder")).to_have_count(0)
                expect(nav.get_by_role("link", name="Employee directory")).to_have_attribute("aria-current", "page")
                if mobile:
                    page.get_by_role("button", name="Menu", exact=True).click()
                name = "QA Directory " + suffix
                page.get_by_label("Search employee").fill(name)
                page.get_by_role("button", name="New employee").click()
                page.get_by_label("Name", exact=True).fill(name)
                page.get_by_role("button", name="Save employee").click()
                row = page.get_by_role("row").filter(has_text=name)
                expect(row).to_be_visible()
                row.get_by_role("button", name="Edit " + name).click()
                page.get_by_label("Name", exact=True).fill(name + " revised")
                page.get_by_role("button", name="Save employee").click()
                expect(page.get_by_role("row").filter(has_text=name + " revised")).to_be_visible()
                page.get_by_role("button", name="Edit " + name + " revised").click()
                expect(page.get_by_role("heading", name="Edit employee")).to_be_visible()
                page.get_by_role("combobox", name="Employment status", exact=True).select_option("false")
                page.get_by_role("button", name="Save employee").click()
                expect(row).to_have_count(0)
                page.get_by_role("combobox", name="Filter status", exact=True).select_option("inactive")
                expect(page.get_by_role("row").filter(has_text=name + " revised")).to_be_visible()
                self.screenshot(page, suffix, "directory")
                page.get_by_role("button", name="Edit " + name + " revised").click()
                page.get_by_role("combobox", name="Employment status", exact=True).select_option("true")
                page.get_by_role("button", name="Save employee").click()
                expect(row).to_have_count(0)

                page.goto("/sat/employees/attendance-history")
                page.get_by_label("Search employee").fill(worker)
                page.get_by_label("From", exact=True).fill("2024-03-02")
                page.get_by_label("To", exact=True).fill("2024-03-02")
                page.get_by_role("button", name="Correct attendance " + worker, exact=False).click()
                arrival = page.get_by_label("Arrival (Sri Lanka)", exact=True)
                arrival.fill("2024-03-02T08:15")
                expect(arrival).to_have_value("2024-03-02T08:15")
                page.get_by_label("Reason", exact=True).fill("Approved synthetic correction")
                page.get_by_role("button", name="Save correction").click()
                expect(page.get_by_text("Approved synthetic correction", exact=True)).to_be_visible()
                history = context.request.get("/sat/api/employees/attendance-history", params={"query": worker, "start": "2024-03-02", "end": "2024-03-02"})
                self.assertEqual(history.status, 200, history.text())
                self.assertEqual(history.json()["rows"][0]["arrival"], "2024-03-02T02:45:00+00:00")
                self.assertEqual(history.json()["audits"][0]["afterIn"], "2024-03-02T02:45:00+00:00")
                self.screenshot(page, suffix, "attendance-report")
                pdf = page.pdf()
                self.assertTrue(pdf.startswith(b"%PDF-") and len(pdf) > 1000)

                page = open_salary(context)
                select_worker(page)
                context.set_offline(True)
                expect(page.get_by_text("No connection. Salary changes are disabled.")).to_be_visible()
                expect(page.get_by_role("heading", name="Recorded outstanding wages", exact=False)).to_have_count(0)
                context.set_offline(False)
                expect(page.get_by_role("heading", name="Recorded outstanding wages", exact=False)).to_be_visible()
                page.get_by_label("Date", exact=True).fill("2024-03-02")
                page.get_by_label("Approved daily wage (LKR)").fill("100.25")
                page.get_by_label("Approved overtime hours").fill("2")
                page.get_by_label("Approved overtime pay (LKR)").fill("30.50")
                page.route("**/sat/api/employees/wages/intent/stage", lost)
                page.get_by_role("button", name="Save record").click()
                expect(page.get_by_role("button", name="Retry saved salary request")).to_be_enabled()
                self.assertEqual(self.report(context, f["employee"])["wages"], [])
            except Exception:
                if context.pages:
                    try:
                        context.pages[0].screenshot(path=str(self.evidence / f"hr-{suffix.lower()}-failure.png"), full_page=True)
                    except Exception:
                        pass
                raise
            finally:
                context.close()

            context = open_context()
            try:
                page = open_salary(context)
                expect(page.get_by_role("button", name="Retry saved salary request")).to_be_enabled()
                save(page, "Retry saved salary request")
                select_worker(page)
                wages = self.report(context, f["employee"])["wages"]
                self.assertEqual(len(wages), 1)
                self.assertEqual(wages[0]["gross"], 13075)
                page.get_by_label("Date", exact=True).fill("2024-03-03")
                page.get_by_label("Approved daily wage (LKR)").fill("100")
                page.route("**/sat/api/employees/wages/intent/commit", lost)
                page.get_by_role("button", name="Save record").click()
                expect(page.get_by_role("alert")).to_be_visible()
                expect(page.get_by_text("Last salary request confirmed:", exact=False)).to_be_visible()
                self.assertEqual(len(self.report(context, f["employee"])["wages"]), 2)
            except Exception:
                if context.pages:
                    try:
                        context.pages[0].screenshot(path=str(self.evidence / f"hr-{suffix.lower()}-failure.png"), full_page=True)
                    except Exception:
                        pass
                raise
            finally:
                context.close()

            context = open_context()
            try:
                page = open_salary(context)
                expect(page.get_by_text("Last salary request confirmed:", exact=False)).to_be_visible()
                select_worker(page)
                def record_kind(kind):
                    page.get_by_label("Record type", exact=True).select_option(kind)
                    expect(page.get_by_role("button", name="Save record")).to_be_enabled()

                advance_ref = "HR-ADV-" + suffix
                record_kind("advance")
                page.get_by_label("Date", exact=True).fill("2024-03-01")
                page.get_by_label("Amount issued (LKR)").fill("25.25")
                page.get_by_label("Advance reference", exact=True).fill(advance_ref)
                save(page)
                self.assertEqual(self.report(context, f["employee"])["advances"][0]["remaining"], 2525)
                for day, paid, deduction, reference in [
                    ("2024-03-02", "30", "10", "HR-PAY-A-" + suffix),
                    ("2024-03-03", "40", "5", "HR-PAY-B-" + suffix)]:
                    record_kind("settlement")
                    page.get_by_label("Date", exact=True).fill("2024-03-10")
                    page.get_by_label("Other wage date", exact=True).fill(day)
                    page.get_by_label("Amount paid (LKR)").fill(paid)
                    page.get_by_label("Other advance reference").fill(advance_ref)
                    page.get_by_label("Approved advance deduction (LKR)").fill(deduction)
                    page.get_by_label("Payment / deduction reference").fill(reference)
                    save(page)
                report = self.report(context, f["employee"])
                self.assertEqual(report["outstanding"], 14575)
                self.assertEqual(report["advances"][0]["remaining"], 1025)
                self.assertEqual(len(report["settlements"]), 2)

                page.get_by_role("table", name="Advances", exact=True).get_by_role("row").filter(has_text=advance_ref).get_by_role("button", name="Match payment").click()
                page.get_by_label("Odoo payment number").fill(f["advance_number"])
                save(page, "Verify payment")
                first = page.get_by_role("row").filter(has_text="HR-PAY-A-" + suffix)
                first.get_by_role("button", name="Match payment").click()
                page.get_by_label("Odoo payment number").fill(f["salary_number"])
                page.get_by_role("checkbox", name="HR-PAY-B-" + suffix, exact=False).check()
                save(page, "Verify payment")
                report = self.report(context, f["employee"])
                self.assertEqual({s["allocationCount"] for s in report["settlements"]}, {2})
                self.assertEqual({s["accounting"] for s in report["settlements"]}, {"verified"})
                self.assertEqual(report["advances"][0]["accounting"], "verified")
                self.screenshot(page, suffix, "matched-salary")

                payment = self.model(context, "account.payment", "read", [[f["salary_payment"]]],
                    fields=["amount", "move_id", "state"])[0]
                self.assertEqual(payment["amount"], 70)
                self.assertEqual(payment["state"], "paid")
                self.assertEqual(payment["move_id"][0], f["salary_move"])
                wizard = self.model(context, "account.move.reversal", "create", [{
                    "move_ids": [[6, 0, [f["salary_move"]]]], "journal_id": f["journal"],
                    "company_id": f["company"], "date": "2024-03-10", "reason": "Synthetic full reversal"}])
                action = self.model(context, "account.move.reversal", "reverse_moves", [[wizard]])
                reversal = self.model(context, "account.move", "read", [[action["res_id"]]],
                    fields=["state", "reversed_entry_id"])[0]
                self.assertEqual(reversal["state"], "posted")
                self.assertEqual(reversal["reversed_entry_id"][0], f["salary_move"])
                page.get_by_role("button", name="Refresh", exact=True).click()
                first.get_by_role("button", name="Void entry").click()
                page.get_by_label("Correction reference").fill("HR-VOID-" + suffix)
                page.get_by_label("Reason", exact=True).fill("Native payment fully reversed")
                save(page, "Void recording")
                report = self.report(context, f["employee"])
                self.assertTrue(all(s["voided"] for s in report["settlements"]))
                self.assertEqual(report["outstanding"], 23075)
                self.assertEqual(report["advances"][0]["remaining"], 2525)
                self.assertEqual(len(report["corrections"]), 2)
                self.screenshot(page, suffix, "reversed-salary")
                page.get_by_label("Employee", exact=True).select_option("0")
                expect(page.get_by_role("heading", name="Factory salary report")).to_be_visible()
                self.screenshot(page, suffix, "factory-salary")
                self.assertTrue(page.pdf().startswith(b"%PDF-"))
                logout = context.request.get("/web/session/logout?redirect=/web/login", max_redirects=0)
                self.assertEqual(logout.status, 303, logout.text())
                denied = context.request.get("/sat/api/employees/wages", max_redirects=0)
                self.assertIn(denied.status, (302, 303, 401, 403), denied.text())
                page.get_by_role("button", name="Refresh", exact=True).click()
                expect(page.get_by_role("heading", name="Factory salary report")).to_have_count(0)
                expect(page.get_by_role("alert")).to_be_visible()
            except Exception:
                if context.pages:
                    try:
                        context.pages[0].screenshot(path=str(self.evidence / f"hr-{suffix.lower()}-failure.png"), full_page=True)
                    except Exception:
                        pass
                raise
            finally:
                context.close()

    def test_desktop_hr(self):
        self.journey("Desktop")

    def test_mobile_hr(self):
        self.journey("Mobile")
