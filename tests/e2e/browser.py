from playwright.sync_api import sync_playwright
import uuid

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    page = browser.new_page(locale="ja-JP")
    page.set_default_timeout(16000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: print(r.status, r.url) if r.status >= 400 else None)
    page.goto("http://nginx/")
    page.locator(".card").first.wait_for()
    page.click("#account")
    page.fill("[name=username]", "browser-" + uuid.uuid4().hex[:12])
    page.fill("[name=password]", uuid.uuid4().hex)
    page.click("button[value=register]")
    page.fill("[name=q]", "Orbit")
    page.click("#search button")
    page.locator(".card", has_text="Orbit").first.click()
    page.click("#add button")
    page.get_by_text("注文確認へ", exact=False).click()
    page.fill("[name=address]", "架空の住所")
    page.click("#checkout button")
    page.get_by_text("配送履歴").wait_for()
    page.set_viewport_size({"width": 375, "height": 810})
    page.click("nav a[href='#catalog']")
    page.locator(".card").first.wait_for()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    browser.close()
    print("PASS browser")
