"""Browser journey. Needs the API and web app running; set BASE_URL and SHOTS if wanted."""
import base64
import hashlib
import hmac
import os
import struct
import time
import uuid

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:3000")
SHOTS = os.environ.get("SHOTS")


def code_at(secret, step):
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1000000:06d}"


def test_journey():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        email = f"{uuid.uuid4().hex}@example.com"

        def shot(name):
            if SHOTS:
                page.screenshot(path=f"{SHOTS}/{name}.png", full_page=True)

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        page.goto(f"{BASE}/dashboard")
        page.wait_for_url("**/login")
        button("New here? Create an account").click()
        page.get_by_label("Email").fill(email)
        page.get_by_label("Password").fill("correct horse battery")
        button("Create account").click()
        page.wait_for_url("**/dashboard")

        page.goto(f"{BASE}/instruments")
        page.get_by_label("Symbol or name").fill("SCOM")
        expect(page.locator("tbody tr")).to_have_count(1)
        button("Watch").click()
        expect(button("Unwatch")).to_be_visible()
        page.get_by_role("link", name="Trade", exact=True).click()

        page.get_by_label("New account name").fill("Practice")
        page.locator("select[name=price_source]").select_option("manual")
        button("Create").click()
        expect(page.get_by_role("status")).to_contain_text("created")
        expect(page.get_by_label("Currency")).to_have_value("KES")
        page.get_by_label("Virtual amount").fill("10000")
        button("Add funds").click()
        expect(page.get_by_role("status")).to_contain_text("funds added")
        page.get_by_label("Enter a price").fill("20")
        button("Record price").click()
        expect(page.get_by_role("status")).to_contain_text("Price recorded")
        page.get_by_label("Quantity").fill("100")
        button("Place simulated order").click()
        expect(page.get_by_role("status")).to_contain_text("filled at 20")

        page.locator("select:has(option[value=stop])").select_option("limit")
        page.get_by_label("Quantity").fill("10")
        page.get_by_label("Limit price").fill("18")
        button("Place simulated order").click()
        expect(page.get_by_role("status")).to_contain_text("waiting")
        button("Cancel").click()
        expect(page.get_by_role("status")).to_contain_text("cancelled")
        shot("paper")

        page.get_by_label("New account name").fill("Simulator")
        page.locator("select[name=price_source]").select_option("simulated")
        button("Create").click()
        expect(page.get_by_text("Simulated price (invented")).to_be_visible()
        page.get_by_label("Virtual amount").fill("100000")
        button("Add funds").click()
        expect(page.get_by_role("status")).to_contain_text("funds added")
        page.locator("select:has(option[value=stop])").select_option("market")
        page.get_by_label("Quantity").fill("5")
        button("Place simulated order").click()
        expect(page.get_by_role("status")).to_contain_text("filled at")

        page.get_by_role("link", name="See chart").click()
        expect(page.get_by_text("SIMULATED DATA")).to_be_visible()
        expect(page.get_by_test_id("chart").locator("canvas").first).to_be_visible()
        page.wait_for_timeout(500)
        shot("chart")

        page.goto(f"{BASE}/assistant")
        expect(page.get_by_text("not configured")).to_be_visible()

        # chat screen, with the server's answers faked in the browser: no AI is called
        def fake(route):
            if route.request.method == "GET":
                route.fulfill(json={"configured": True})
            else:
                route.fulfill(json={"reply": "Stand-in answer"})

        page.route("**/api/v1/assistant", fake)
        page.reload()
        page.get_by_label("Your question").fill("What is a stop order?")
        button("Send").click()
        expect(page.get_by_text("Stand-in answer")).to_be_visible()
        shot("assistant")
        page.unroute("**/api/v1/assistant")

        page.goto(f"{BASE}/markets")
        expect(page.get_by_role("link", name="Nairobi Securities Exchange")).to_be_visible()
        shot("markets")
        page.get_by_role("link", name="Nairobi Securities Exchange").click()
        expect(page.get_by_text("Safaricom")).to_be_visible()

        # two-step login, using the app's own code generator as the "phone"
        page.goto(f"{BASE}/account")
        page.get_by_label("Current password").first.fill("correct horse battery")
        button("Set up").click()
        secret = page.get_by_test_id("secret").inner_text()
        step = int(time.time()) // 30
        page.get_by_label("6-digit code").fill(code_at(secret, step - 1))
        button("Turn on").click()
        expect(page.get_by_test_id("recovery").locator("li")).to_have_count(8)
        shot("account")
        button("Sign out").first.click()
        page.wait_for_url("**/login")
        page.get_by_label("Email").fill(email)
        page.get_by_label("Password").fill("correct horse battery")
        button("Sign in").click()
        page.get_by_label("Two-step code").fill(code_at(secret, step))
        button("Sign in").click()
        page.wait_for_url("**/dashboard")

        page.set_viewport_size({"width": 390, "height": 844})
        for path in ["/", "/dashboard", "/markets", "/instruments", "/paper", "/charts", "/assistant", "/academy", "/account"]:
            page.goto(BASE + path)
            page.wait_for_load_state("networkidle")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), path
        shot("mobile")
        assert not problems, problems
        browser.close()
