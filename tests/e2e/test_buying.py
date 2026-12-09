"""Real supplier, receipt, vendor bill, utility and payments on both viewports."""
import unittest
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from playwright.sync_api import expect
import test_stock


class BuyingAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_stock.StockAcceptance.setUpClass.__func__(cls)

    context = test_stock.StockAcceptance.context

    def test_buying_and_utility_operator_journey(self):
        f = self.fixture
        day = datetime.now(ZoneInfo("Asia/Colombo")).date()
        due = day + timedelta(days=14)
        for index, viewport in enumerate(({"width": 1280, "height": 800}, {"width": 390, "height": 844})):
            with self.subTest(viewport=viewport):
                context = self.context("qa_buying", viewport=viewport, service_workers="block",
                                       is_mobile=index == 1, has_touch=index == 1)
                page = context.new_page()
                page.goto("/sat/?area=purchasing")
                page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(f["buying_warehouse"]))
                supplier = f"QA Browser Vendor {index}"
                page.get_by_text("New supplier", exact=True).click()
                page.get_by_label("Supplier name", exact=True).fill(supplier)
                page.get_by_label("Supplier phone", exact=True).fill("0700000000")
                page.get_by_role("button", name="Save supplier", exact=True).click()
                expect(page.get_by_text("Supplier saved.", exact=True)).to_be_visible()
                evidence = Path("browser-evidence")
                evidence.mkdir(exist_ok=True)
                page.screenshot(path=str(evidence / f"supplier-entry-{index}.png"), full_page=True)
                sid = int(page.get_by_role("combobox", name="Supplier", exact=True).input_value())
                page.get_by_role("button", name="Edit supplier", exact=True).click()
                page.get_by_label("Supplier phone", exact=True).fill("0710000000")
                page.get_by_role("button", name="Save supplier", exact=True).click()
                expect(page.get_by_text(supplier + " · 0710000000", exact=False)).to_be_visible()
                page.get_by_role("combobox", name="Purchase material", exact=True).select_option(str(f["buying_raw"]))
                page.get_by_role("button", name="Add material", exact=True).click()
                page.get_by_label("Order quantity for QA Buying Cement").fill("10")
                page.get_by_label("Unit price for QA Buying Cement").fill("100")
                page.get_by_label("Supplier reference", exact=True).fill(f"QA-PO-{index}")
                page.get_by_role("button", name="Submit purchase order").click()
                expect(page.get_by_role("status").filter(has_text="Confirmed")).to_be_visible()
                orders = context.request.get("/sat/api/purchasing/supplier-history", params={"supplier_id": sid}).json()["orders"]
                self.assertEqual(len(orders), 1)
                order = orders[0]
                self.assertEqual(order["total"], 1000)
                page.screenshot(path=str(evidence / f"purchase-order-{index}.png"), full_page=True)
                page.get_by_role("combobox", name="Purchase receipt", exact=True).select_option(str(order["receipts"][0]["id"]))
                page.get_by_label("Delivery note").fill(f"QA-BUY-RECEIPT-{index}")
                page.get_by_label("Supplier representative").fill("QA Representative")
                page.get_by_role("combobox", name="Receiving employee", exact=True).select_option(str(f["buying_employee"]))
                page.get_by_label("Received quantity for QA Buying Cement").fill("10")
                page.get_by_role("button", name="Confirm receipt").click()
                expect(page.get_by_role("status").filter(has_text="recorded.")).to_be_visible()
                page.get_by_text("Bill received materials", exact=True).click()
                page.get_by_role("combobox", name="Purchase order", exact=True).select_option(str(order["id"]))
                page.get_by_role("button", name="Create or reopen supplier bill").click()
                page.get_by_label("Supplier bill reference").fill(f"QA-VB-{index}")
                page.get_by_label("Invoice date", exact=True).fill(day.isoformat())
                page.get_by_label("Payment due date", exact=True).fill(due.isoformat())
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Post bill", exact=True).click()
                expect(page.get_by_text("Outstanding LKR 1000.00", exact=False)).to_be_visible()
                page.screenshot(path=str(evidence / f"supplier-bill-{index}.png"), full_page=True)

                def pay(amount, reference, remaining):
                    page.get_by_label("Payment amount (LKR)").fill(str(amount))
                    page.get_by_role("combobox", name="Payment method", exact=True).select_option(str(f["buying_method"]))
                    page.get_by_label("Unique voucher / cheque reference").fill(reference)
                    page.get_by_role("button", name="Record payment", exact=True).click()
                    expect(page.get_by_text(f"Outstanding LKR {remaining:.2f}", exact=False)).to_be_visible()
                    expect(page.get_by_role("row").filter(has_text=reference)).to_be_visible()

                pay(300, f"QA-VB-PART-{index}", 700)
                pay(700, f"QA-VB-FINAL-{index}", 0)
                self.assertEqual(context.request.get("/sat/api/expenses/payment-report").status, 403)
                manager = self.context("qa_buying_manager", viewport=viewport, service_workers="block")
                mpage = manager.new_page()
                mpage.goto("/sat/?area=purchasing")
                mpage.get_by_text("Configure utility account", exact=True).click()
                mpage.get_by_label("Account name", exact=True).fill(f"QA Utility {index}")
                mpage.get_by_label("Account number", exact=True).fill(f"QA-ACCOUNT-{index}")
                mpage.get_by_role("combobox", name="Utility supplier", exact=True).select_option(str(sid))
                mpage.get_by_role("button", name="Save utility account", exact=True).click()
                expect(mpage.get_by_text("Recorded successfully.", exact=True)).to_be_visible()
                account = next(a for a in manager.request.get("/sat/api/expenses/options").json()["accounts"]
                               if a["reference"] == f"QA-ACCOUNT-{index}")
                finance = self.context("qa_buying_finance", viewport=viewport, service_workers="block",
                                       is_mobile=index == 1, has_touch=index == 1)
                page = finance.new_page()
                page.goto("/sat/?area=purchasing")
                expect(page.get_by_role("heading", name="Supplier bills and utilities")).to_be_visible()
                expect(page.get_by_role("combobox", name="Warehouse", exact=True)).to_have_count(0)
                self.assertEqual(finance.request.get("/sat/api/catalog").status, 403)
                page.get_by_text("New utility bill", exact=True).click()
                page.get_by_role("combobox", name="Utility account", exact=True).select_option(str(account["id"]))
                page.get_by_role("combobox", name="Expense product", exact=True).select_option(str(f["buying_service"]))
                page.get_by_role("combobox", name="Purchase journal", exact=True).select_option(str(f["buying_journal"]))
                page.get_by_label("Bill date", exact=True).fill(day.isoformat())
                page.get_by_label("Due date", exact=True).fill(due.isoformat())
                page.get_by_label("Bill reference", exact=True).fill(f"QA-UTILITY-{index}")
                page.get_by_label("Net amount (LKR)").fill("500")
                page.get_by_role("button", name="Create draft utility bill").click()
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Post bill", exact=True).click()
                expect(page.get_by_text("Outstanding LKR 500.00", exact=False)).to_be_visible()
                page.screenshot(path=str(evidence / f"utility-bill-{index}.png"), full_page=True)
                pay(200, f"QA-UTIL-PART-{index}", 300)
                pay(300, f"QA-UTIL-FINAL-{index}", 0)
                page.get_by_role("combobox", name="Bill supplier filter", exact=True).select_option(str(sid))
                table = page.get_by_role("table", name="Vendor bill history")
                expect(table.get_by_role("row").filter(has_text=supplier)).to_have_count(2)
                mpage.reload()
                mpage.get_by_label("Posted invoice date").fill(day.isoformat())
                expect(mpage.get_by_role("table", name="Vendor bill history").get_by_role("row").filter(has_text=supplier)).to_have_count(2)
                mpage.get_by_label("Payment report date").fill(day.isoformat())
                report = mpage.get_by_role("table", name="Daily supplier payments")
                expect(report.get_by_role("row").filter(has_text=supplier)).to_have_count(4)
                payments = manager.request.get("/sat/api/expenses/payment-report", params={"day": day.isoformat()}).json()["rows"]
                self.assertEqual(sum(p["amount"] for p in payments if p["supplier"] == supplier), 1500)
                mpage.screenshot(path=str(evidence / f"supplier-reports-{index}.png"), full_page=True)
