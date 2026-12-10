"""Browser acceptance for disposable extension-bearing and core-only installations."""
import ipaddress
import os
import sys
from playwright.sync_api import sync_playwright, expect


def base(address):
    if not ipaddress.ip_address(address).is_private:
        raise ValueError("Disposable local bridge address required")
    return "http://" + address + ":8069"


def verify(core, extended, active):
    if os.environ.get("SAT_QA_DISPOSABLE") != "1":
        raise RuntimeError("Disposable extension browser test only")
    password = os.environ["SAT_QA_PASSWORD"]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        def context(url, login):
            ctx = browser.new_context(base_url=url)
            response = ctx.request.post("/web/session/authenticate", data={
                "jsonrpc": "2.0", "method": "call", "params": {
                    "db": "saturday", "login": login, "password": password}})
            assert response.json().get("result", {}).get("uid"), "Authentication failed"
            return ctx

        with context(core, "qa_plain") as plain:
            assert plain.request.get("/sat/api/navigation").json()["extensions"] == []
            assert plain.request.get("/sat/api/extensions/reference").status == 404
        with context(extended, "qa_plain") as denied:
            assert denied.request.get("/sat/api/navigation").json()["extensions"] == []
            assert denied.request.get("/sat/api/extensions/reference").status == 403
            assert denied.request.get("/sat/extensions/reference").status == 403
        with context(extended, "qa_extension") as allowed:
            page = allowed.new_page()
            page.goto("/sat/")
            link = page.get_by_role("link", name="Reference report", exact=True)
            if active:
                expect(link).to_be_visible()
                link.click()
                expect(page.get_by_role("heading", name="Reference report")).to_be_visible()
                expect(page.get_by_role("row").filter(has_text="QA Preserved Contact")).to_contain_text("Synthetic reference")
                expect(page.get_by_text("QA Foreign Contact")).to_have_count(0)
                response = allowed.request.get("/sat/api/extensions/reference")
                assert response.status == 200 and "no-store" in response.headers["cache-control"]
                assert len(response.json()["rows"]) == 1
                page.set_viewport_size({"width": 390, "height": 844})
                expect(page.get_by_role("heading", name="Reference report")).to_be_visible()
                page.get_by_role("button", name="Refresh", exact=True).click()
                expect(page.get_by_text("Synthetic reference")).to_be_visible()
            else:
                assert allowed.request.get("/sat/api/navigation").json()["extensions"] == []
                expect(link).to_have_count(0)
                assert allowed.request.get("/sat/api/extensions/reference").status == 403
                assert allowed.request.get("/sat/extensions/reference").status == 403
        browser.close()
    print("Extension role and independent deployment browser checks passed: " + str(active))


if __name__ == "__main__":
    verify(base(sys.argv[1]), base(sys.argv[2]), sys.argv[3] == "active")
