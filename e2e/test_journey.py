"""Browser journey. Needs the API and web app running; set BASE_URL and SHOTS if wanted."""
import base64
import hashlib
import hmac
import os
import struct
import subprocess
import sys
import time
import uuid

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:3000")
SHOTS = os.environ.get("SHOTS")
API_DIR = os.path.join(os.path.dirname(__file__), "..", "apps", "api")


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

        page.goto(BASE)
        shot("landing")

        # emailed-code screen, with the server's answer faked in the browser (no mail server here)
        page.route("**/api/v1/auth/register", lambda r: r.fulfill(status=201, json={"email": email, "needs_code": True}))
        page.goto(f"{BASE}/login")
        button("New here? Create an account").click()
        page.get_by_label("Email").fill(email)
        page.get_by_label("Password").fill("correct horse battery")
        button("Create account").click()
        expect(page.get_by_label("Code from your email")).to_be_visible()
        shot("code")
        page.unroute("**/api/v1/auth/register")

        page.goto(f"{BASE}/dashboard")
        page.wait_for_url("**/login")
        button("New here? Create an account").click()
        page.get_by_label("Email").fill(email)
        page.get_by_label("Password").fill("correct horse battery")
        button("Create account").click()
        page.wait_for_url("**/dashboard")
        expect(page.get_by_role("heading", name="Heatmap (simulated)")).to_be_visible()
        expect(page.get_by_label("Simulated prices")).to_be_visible()
        page.wait_for_timeout(500)
        shot("dashboard")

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
        for name in ["Bollinger bands", "Ichimoku", "Parabolic SAR", "RSI 14", "MACD"]:
            page.get_by_label(name).check()
        page.locator("select[name=interval]").select_option("1h")
        expect(page.get_by_test_id("chart").locator("canvas").first).to_be_visible()
        page.wait_for_timeout(1500)
        shot("chart")

        page.goto(f"{BASE}/paper")
        page.get_by_label("Active account").select_option(label="Simulator (simulated prices)")
        page.get_by_label("Currency").fill("USD")
        page.get_by_label("Virtual amount").fill("100000")
        button("Add funds").click()
        expect(page.get_by_role("status")).to_contain_text("funds added")

        page.goto(f"{BASE}/futures")
        page.get_by_label("Paper account").select_option(label="Simulator")
        page.get_by_label("Contracts").fill("2")
        button("Sell (short)").click()
        expect(page.get_by_role("status")).to_contain_text("Opened short 2 GOLD")
        shot("futures")
        button("Close").click()
        expect(page.get_by_role("status")).to_contain_text("Closed with")

        page.goto(f"{BASE}/bots")
        page.get_by_label("Paper account").select_option(label="Simulator")
        button("Run backtest").click()
        expect(page.get_by_role("heading", name="Backtest result (simulated prices)")).to_be_visible()
        shot("backtest")
        button("Save bot").click()
        expect(page.get_by_role("status")).to_contain_text("Bot saved")
        button("Start").click()
        expect(page.get_by_text("RUNNING")).to_be_visible()
        subprocess.run([sys.executable, "-c", "from app import worker; worker.run_once()"], cwd=API_DIR, check=True)
        page.reload()
        page.get_by_label("Paper account").select_option(label="Simulator")
        expect(page.get_by_text("Last checked: never")).to_have_count(0)
        shot("bots")
        button("Stop all my bots").click()
        expect(page.get_by_role("status")).to_contain_text("Stopped 1")

        # demo wallet: send to another wallet, launch a token, stake
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{BASE}/wallet")
        page.locator("main select").first.select_option(label="Practice")
        address = page.get_by_test_id("address").inner_text()
        page.locator("main select").first.select_option(label="Demo")
        expect(page.get_by_role("cell", name="10,000").first).to_be_visible()
        page.get_by_label("To wallet address").fill(address)
        page.get_by_label("Asset").select_option("USD")
        page.get_by_label("Amount").fill("250")
        button("Send").click()
        expect(page.get_by_role("status")).to_contain_text("Sent 250 USD")
        shot("wallet")

        page.goto(f"{BASE}/launchpad")
        token = "E" + uuid.uuid4().hex[:6].upper()
        page.get_by_label("Symbol (4 to 8)").fill(token)
        page.get_by_label("Token name").fill("Journey token")
        page.get_by_label("Total supply").fill("1000000")
        page.get_by_label("Staking reward % a year").fill("12")
        button("Launch demo token").click()
        expect(page.get_by_role("status")).to_contain_text("launched")
        shot("launchpad")

        page.goto(f"{BASE}/staking")
        page.get_by_label("Amount to stake").fill("1000")
        button("Stake").click()
        expect(page.get_by_role("status")).to_contain_text("Staked 1000")
        shot("staking")
        button("Unstake").click()
        expect(page.get_by_role("status")).to_contain_text("Unstaked")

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
        expect(page.get_by_role("cell", name="Safaricom")).to_be_visible()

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

        # ID and selfie: another person submits, this user reviews as administrator
        photo = {"name": "p.png", "mimeType": "image/png", "buffer": page.screenshot()}
        applicant = browser.new_context().new_page()
        applicant.goto(f"{BASE}/login")
        applicant.get_by_role("button", name="New here? Create an account").click()
        other = f"{uuid.uuid4().hex}@example.com"
        applicant.get_by_label("Email").fill(other)
        applicant.get_by_label("Password").fill("correct horse battery")
        applicant.get_by_role("button", name="Create account", exact=True).click()
        applicant.wait_for_url("**/dashboard")
        applicant.goto(f"{BASE}/identity")
        applicant.locator("input[name=id]").set_input_files(photo)
        applicant.locator("input[name=selfie]").set_input_files(photo)
        applicant.get_by_role("checkbox").check()
        applicant.get_by_role("button", name="Send for review").click()
        expect(applicant.get_by_role("heading", name="Waiting for review")).to_be_visible()

        subprocess.run([sys.executable, "-m", "app.make_admin", email], cwd=API_DIR, check=True)
        page.goto(f"{BASE}/admin")
        page.locator("tr", has_text=other).get_by_role("button", name="Review").click()
        expect(page.get_by_alt_text("Selfie")).to_be_visible()
        page.wait_for_function("[...document.images].every(i => i.complete && i.naturalWidth > 0)")
        button("Approve").click()
        expect(page.locator("tr", has_text=other)).to_have_count(0)
        applicant.reload()
        expect(applicant.get_by_role("heading", name="Verified")).to_be_visible()

        page.set_viewport_size({"width": 390, "height": 844})
        for path in ["/", "/dashboard", "/markets", "/instruments", "/paper", "/real", "/wallet", "/launchpad", "/staking", "/futures", "/bots", "/charts", "/assistant", "/academy", "/account", "/identity", "/admin", "/login"]:
            page.goto(BASE + path)
            page.wait_for_load_state("networkidle")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), path
        shot("mobile")
        page.goto(f"{BASE}/dashboard")
        page.get_by_role("button", name="Menu").click()
        page.get_by_role("link", name="Paper Trading", exact=True).click()
        page.wait_for_url("**/paper")
        assert not problems, problems
        browser.close()
