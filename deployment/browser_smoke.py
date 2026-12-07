from pathlib import Path
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

from deployment.qa_server import unavailable_server

origin = "http://127.0.0.1:8069"
output = Path("browser-evidence")
output.mkdir(exist_ok=True)
for attempt in range(60):
    try:
        with urlopen(origin + "/web/login", timeout=3) as response:
            if response.status == 200:
                break
    except OSError:
        time.sleep(2)
else:
    raise SystemExit("Odoo did not become ready")

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    for name, viewport in [("desktop", {"width": 1280, "height": 800}),
                           ("mobile", {"width": 390, "height": 844})]:
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        page.goto(origin + "/web/login?redirect=/sat/")
        page.locator('input[name="login"]').fill("sat_browser_test")
        page.locator('input[name="password"]').fill("ci-only-browser-password")
        page.locator('button[type="submit"]').click()
        expect(page.get_by_role("heading", name="Stock finder")).to_be_visible(timeout=30000)
        catalog = context.request.get(origin + "/sat/api/catalog")
        assert catalog.ok and "application/json" in catalog.headers.get("content-type", ""), f"Catalogue status: {catalog.status}"
        product = next((item for item in catalog.json()["templates"] if item["name"] == "CI paving stone"), None)
        assert product, "Seeded product not returned by authenticated catalogue"
        selector = page.get_by_role("combobox", name="Product", exact=True)
        expect(selector).to_be_visible(timeout=15000)
        warehouse = catalog.json()["warehouses"][0]
        stock = context.request.get(origin + "/sat/api/stock", params={
            "template_id": product["id"], "warehouse_id": warehouse["id"],
        })
        assert stock.ok, f"Seeded stock API status: {stock.status}"
        assert stock.json()["count"] == 1 and stock.json()["rows"][0]["available"] == 75
        selector.select_option(str(product["id"]))
        page.get_by_role("combobox", name="Warehouse", exact=True).select_option(str(warehouse["id"]))
        expect(page.get_by_text("Available stock", exact=True)).to_be_visible()
        page.get_by_label("Required quantity").fill("75")
        expect(page.get_by_text("Enough stock", exact=True)).to_be_visible()
        page.get_by_label("Required quantity").fill("76")
        expect(page.get_by_text("Not enough stock", exact=True)).to_be_visible()
        page.get_by_role("button", name="Refresh").click()
        expect(page.get_by_text("Not enough stock", exact=True)).to_be_visible()
        page.screenshot(path=output / f"{name}.png", full_page=True)
        manifest = page.request.get(origin + "/saturday_ops/static/app/manifest.webmanifest")
        assert manifest.ok and manifest.json()["start_url"] == "/sat/"
        page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=30000)
        with unavailable_server(origin):
            page.reload(wait_until="domcontentloaded")
            expect(page.get_by_role("heading", name="No connection")).to_be_visible()
            expect(page.get_by_text("Available stock", exact=True)).to_have_count(0)
            page.screenshot(path=output / f"{name}-offline.png")
        page.get_by_role("button", name="Try again").click()
        expect(page.get_by_role("heading", name="Stock finder")).to_be_visible()
        context.close()
    browser.close()
print("Desktop and mobile browser journeys passed")
