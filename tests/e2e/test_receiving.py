"""Desktop and mobile receipt entry on independent synthetic purchase orders."""
import csv
import unittest
from pathlib import Path
from playwright.sync_api import expect

import test_stock


class ReceivingAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_stock.StockAcceptance.setUpClass.__func__(cls)

    context = test_stock.StockAcceptance.context

    def test_native_partial_receipt_on_desktop_and_mobile(self):
        for index, viewport in enumerate(({"width": 1280, "height": 800}, {"width": 390, "height": 844})):
            with self.subTest(viewport=viewport):
                context = self.context("qa_receiving", viewport=viewport, service_workers="block",
                                       is_mobile=index == 1, has_touch=index == 1)
                page = context.new_page()
                page.goto("/sat/?area=purchasing")
                response = context.request.get("/sat/api/purchasing", params={"warehouse_id": self.fixture["warehouse"]})
                self.assertEqual(response.status, 200, response.text())
                self.assertTrue(response.json()["canPurchase"])
                expect(page.get_by_role("heading", name="Purchasing and expenses")).to_be_visible()
                page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(self.fixture["warehouse"]))
                expect(page.get_by_role("heading", name="Receive raw materials")).to_be_visible()
                page.get_by_role("combobox", name="Purchase receipt", exact=True).select_option(str(self.fixture["receipts"][index]))
                page.get_by_label("Delivery note").fill(f"QA-RECEIPT-{index}-PART1")
                page.get_by_label("Supplier representative").fill("QA Representative")
                page.get_by_role("combobox", name="Receiving employee", exact=True).select_option(str(self.fixture["receiver"]))
                page.get_by_label("Received quantity for QA Receiving Dolomite").fill("6")
                page.get_by_role("button", name="Confirm receipt").click()
                expect(page.get_by_role("status").filter(has_text="recorded.")).to_be_visible()
                page.get_by_role("button", name="Open backorder", exact=False).click()
                page.get_by_label("Delivery note").fill(f"QA-RECEIPT-{index}-PART2")
                page.get_by_label("Supplier representative").fill("QA Representative")
                page.get_by_role("combobox", name="Receiving employee", exact=True).select_option(str(self.fixture["receiver"]))
                page.get_by_label("Received quantity for QA Receiving Dolomite").fill("4")
                page.get_by_role("button", name="Confirm receipt").click()
                expect(page.get_by_role("status").filter(has_text="recorded.")).to_be_visible()
                report = page.get_by_role("table", name="Daily material movements")
                history = context.request.get("/sat/api/purchasing/material-history", params={"warehouse_id": self.fixture["warehouse"]})
                self.assertEqual(history.status, 200, history.text())
                matching = [row for row in history.json()["rows"] if row["name"] == "QA Receiving Dolomite"]
                self.assertEqual(len(matching), (index+1)*2, history.json())
                self.assertEqual(sum(row["quantity"] for row in matching), (index+1)*10)
                expect(report.get_by_text("QA Receiving Dolomite", exact=True)).to_have_count((index+1)*2)
                with page.expect_download() as download:
                    page.get_by_role("button", name="Export Material movements page (CSV)").click()
                with Path(download.value.path()).open(encoding="utf-8-sig", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                exported = [row for row in rows if row["Material"] == "QA Receiving Dolomite"]
                self.assertEqual(len(exported), len(matching))
                self.assertEqual(sum(float(row["Quantity"]) for row in exported), (index+1)*10)
                evidence = Path("browser-evidence")
                evidence.mkdir(exist_ok=True)
                page.screenshot(path=str(evidence / f"receiving-report-{viewport['width']}.png"), full_page=True)
                page.reload()
                expect(page.get_by_role("heading", name="Daily material movements")).to_be_visible()
                expect(report.get_by_text("QA Receiving Dolomite", exact=True)).to_have_count((index+1)*2)
                response = context.request.get("/sat/api/purchasing", params={"warehouse_id":self.fixture["warehouse"]})
                self.assertEqual(response.status, 200)
                row = next(row for row in response.json()["rows"] if row["id"]==self.fixture["receiving_raw"])
                self.assertEqual(row["onHand"], (index+1)*10)
