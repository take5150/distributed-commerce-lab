from playwright.sync_api import sync_playwright
import base64
import json
import os
import uuid
from datetime import datetime, timedelta, timezone


image = {
    "name": "商品画像.png",
    "mimeType": "image/png",
    "buffer": base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGM4VBAIAAN7AYT38BKXAAAAAElFTkSuQmCC"
    ),
}


def check_flow(page):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto("http://nginx/#flow")
    service = page.locator(".flow-service")
    inventory = page.locator('[data-service="Inventory"] span')
    order = page.locator('[data-service="Order"] span')
    page.locator("#flow-title", has_text="注文を送信").wait_for()
    assert service.count() == 9
    assert page.locator("#flow-events button").count() == 14

    page.select_option("#flow-case", "failure")
    page.locator(".flow-timeline button", has_text="Change · release").click()
    assert "10 点" in inventory.inner_text() and order.inner_text() == "CANCELLED"
    page.select_option("#flow-mode", "choreography")
    assert "PaymentFailed" in page.inner_text("#flow-message")
    assert "9 → 10" in page.inner_text("#flow-diff")
    assert order.inner_text() == "CREATED"
    assert page.inner_text("#flow-sqs .active") == "inventory"
    assert page.evaluate("""() => {
        const board = document.querySelector('.flow-board').getBoundingClientRect()
        const panel = document.querySelector('.flow-execution').getBoundingClientRect()
        return board.right <= panel.left && board.top === panel.top &&
            document.documentElement.scrollWidth <= innerWidth
    }""")
    calls = page.locator("#flow-calls button")
    calls.filter(has_text="receive_message").click()
    assert "Inventory → SQS" in page.inner_text("#flow-current")
    assert page.inner_text("#flow-poll .current") == "受信待ち"
    assert page.locator("#flow-route .current[marker-start]").count() == 1
    assert "9 点" in inventory.inner_text()
    assert "Receipt" not in page.inner_text("#flow-diff")
    calls.filter(has_text="schema.validate").click()
    assert "SQS → Inventory" in page.inner_text("#flow-current")
    assert page.inner_text("#flow-poll .current") == "受信"
    assert page.locator("#flow-route .current[marker-end]").count() == 1
    calls.filter(has_text="consumer.handle").click()
    assert "10 点" in inventory.inner_text()
    assert "Receipt" in page.inner_text("#flow-diff")
    calls.filter(has_text="delete_message").click()
    assert page.inner_text("#flow-poll .current") == "削除"
    assert "10 点" in inventory.inner_text()
    page.click("#flow-prev")
    assert "9 点" in inventory.inner_text()
    page.click("#flow-next")
    inventory.click()
    assert "RELEASED" in page.inner_text("#flow-store")
    page.keyboard.press("Escape")
    page.click("#flow-json summary")
    assert '"event": "PaymentFailed"' in page.inner_text("#flow-json pre")

    page.select_option("#flow-speed", "2")
    page.click("#flow-play")
    page.wait_for_selector('#flow-packet[visibility="visible"]')
    page.click("#flow-play")
    assert "再開" in page.inner_text("#flow-play")
    page.click("#flow-play")
    page.wait_for_function("document.querySelector('#flow-title').textContent === '注文を取り消す'")
    page.click("#flow-play")
    page.click('[data-event="ShippingDelivered"]')
    assert "購読なし" in page.inner_text("#flow-message")
    assert "receive_message" not in page.inner_text("#flow-calls")
    assert page.inner_text('[data-service="Shipping"] span') == "DELIVERED"
    assert order.inner_text() == "SHIPPING"

    page.set_viewport_size({"width": 375, "height": 810})
    page.click('[data-event="ProductUpdated"]')
    assert "index.project" in page.inner_text("#flow-calls")
    assert "Receipt.objects" not in page.inner_text("#flow-calls")
    assert "3,500" in page.inner_text('[data-service="Search"]')
    page.click("#flow-prev")
    assert "3,200" in page.inner_text('[data-service="Search"]')
    assert "3,500" in page.inner_text('[data-service="Product"]')
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.set_viewport_size({"width": 1280, "height": 720})
    page.click("nav a[href='#catalog']")
    page.locator("#flow").wait_for(state="hidden")


def check_product_registration(admin, buyer, buyer_headers):
    path = "/api/product/products"
    name = "ブラウザ登録 " + uuid.uuid4().hex[:12]
    assert not buyer.get_by_role("link", name="商品登録").is_visible()
    order_url = buyer.url
    try:
        buyer.evaluate("location.hash = 'product-new'")
        assert (
            buyer.request.post(
                path,
                headers=buyer_headers,
                data={"name": name, "category": "書籍", "price": 1200},
            ).status
            == 403
        )
        buyer.get_by_text("商品登録には管理者権限が必要です。").wait_for()
        assert not buyer.get_by_role("button", name="商品を登録する").is_visible()
    finally:
        buyer.goto(order_url)
    buyer.get_by_role("heading", name="配送履歴").wait_for()

    admin.get_by_role("link", name="商品登録").click()
    admin.set_viewport_size({"width": 375, "height": 810})
    form = admin.locator("#product-new")
    form.get_by_label("商品名").fill(name)
    form.get_by_label("カテゴリ").fill("書籍")
    form.get_by_label("価格（円）").fill("1200")
    form.get_by_label("属性名").fill("著者")
    form.get_by_role("button", name="商品を登録する").click()
    form.get_by_role("alert").wait_for()
    assert "属性名と値" in form.get_by_role("alert").inner_text()
    assert form.get_by_label("商品名").input_value() == name
    form.get_by_label("値", exact=True).fill("検証用")
    form.get_by_role("button", name="属性を追加").click()
    form.get_by_label("属性名").last.fill("版")
    form.get_by_label("値", exact=True).last.fill("初版")
    file = form.get_by_label("商品画像")
    file.set_input_files({"name": "test.txt", "mimeType": "text/plain", "buffer": b"test"})
    form.get_by_role("button", name="商品を登録する").click()
    form.get_by_text("4 MB以下のPNG・JPEG・WebP画像を選んでください。").wait_for()
    file.set_input_files(image)
    assert admin.evaluate("document.documentElement.scrollWidth<=innerWidth")
    with (
        admin.expect_response("**/api/product/products") as saved,
        admin.expect_response("**/api/product/products/*/image") as uploaded,
    ):
        form.get_by_role("button", name="商品を登録する").click()
    assert saved.value.ok
    product = saved.value.json()
    token = admin.evaluate("JSON.parse(localStorage.labUser).token")
    headers = {"Authorization": "Bearer " + token}
    image_url = path + "/" + product["id"] + "/image"
    try:
        assert uploaded.value.ok
        asset = "/api/product/images/" + uploaded.value.json()["image"]
        response = buyer.request.get(asset)
        assert response.headers["content-type"] == "image/png"
        assert response.body() == image["buffer"]
        assert product["attributes"] == {"著者": "検証用", "版": "初版"}
        admin.get_by_role("heading", name=name).wait_for()
        photo = admin.get_by_role("img", name="商品写真")
        assert photo.get_attribute("src") == asset
        admin.wait_for_function("document.querySelector('.detail img')?.naturalWidth > 0")
        stock = admin.locator("#initial-stock")
        stock.get_by_label("数量").fill("3")
        stock.get_by_role("button", name="初期在庫を登録する").click()
        admin.get_by_text("在庫 3 点", exact=True).wait_for()
        assert admin.get_by_role("button", name="カートに追加").is_enabled()
        assert not stock.is_visible()
        assert admin.evaluate("document.documentElement.scrollWidth<=innerWidth")
        admin.wait_for_function(
            """async ({name, image}) => {
                const response = await fetch('/api/search/search?q=' + encodeURIComponent(name))
                const rows = await response.json()
                return Array.isArray(rows) && rows.some(p => p.name === name && p.image === image)
            }""",
            arg={"name": name, "image": uploaded.value.json()["image"]},
            polling=500,
        )
    finally:
        assert admin.request.delete(image_url, headers=headers).ok
        deleted = admin.request.delete(path + "/" + product["id"], headers=headers)
        assert deleted.ok
        admin.set_viewport_size({"width": 1280, "height": 720})


def check_image_retry(admin):
    upload = "**/api/product/products/*/image"
    name = "画像再試行 " + uuid.uuid4().hex[:12]
    admin.get_by_role("link", name="商品登録").click()
    form = admin.locator("#product-new")
    form.get_by_label("商品名").fill(name)
    form.get_by_label("カテゴリ").fill("書籍")
    form.get_by_label("価格（円）").fill("1200")
    form.get_by_label("商品画像").set_input_files(image)
    admin.route(upload, lambda route: route.fulfill(status=503), times=1)
    with admin.expect_response("**/api/product/products") as saved:
        form.get_by_role("button", name="商品を登録する").click()
    assert saved.value.ok
    path = "/api/product/products/" + saved.value.json()["id"]
    token = admin.evaluate("JSON.parse(localStorage.labUser).token")
    headers = {"Authorization": "Bearer " + token}
    try:
        admin.get_by_role("heading", name=name).wait_for()
        assert not admin.get_by_role("img", name="商品写真").is_visible()
        admin.locator("#notice", has_text="商品は登録済みです。").wait_for()
        admin.get_by_label("商品画像").set_input_files(image)
        with admin.expect_response(upload) as retried:
            admin.get_by_role("button", name="画像をアップロードする").click()
        assert retried.value.ok
        assert retried.value.url.endswith(path + "/image")
        admin.get_by_role("img", name="商品写真").wait_for()
    finally:
        assert admin.request.delete(path + "/image", headers=headers).ok
        assert admin.request.delete(path, headers=headers).ok


def check_manual_shipping(browser, buyer):
    order_url = buyer.url
    order_id = order_url.rsplit("/", 1)[1]
    shipment_path = "/api/shipping/shipments/" + order_id
    headers = {
        "Authorization": "Bearer " + buyer.evaluate("JSON.parse(localStorage.labUser).token")
    }
    assert not buyer.locator('nav a[href="#shipping"]').is_visible()
    assert not buyer.get_by_role("button", name="発送する").is_visible()
    assert buyer.request.get(shipment_path, headers=headers).json()["status"] == "REGISTERED"
    assert buyer.request.get("/api/shipping/shipments/manage", headers=headers).status == 403
    denied = buyer.request.patch(shipment_path, headers=headers, data={"status": "SHIPPED"})
    assert denied.status == 403

    assert not buyer.locator('nav a[href="#databases"]').is_visible()
    assert buyer.request.get("/api/db-status/order", headers=headers).status == 403
    assert buyer.request.get("/api/db-rows/order/core_order", headers=headers).status == 403
    admin = browser.new_page(locale="ja-JP", base_url="http://nginx")
    admin.set_default_timeout(16000)
    try:
        admin.goto("http://nginx/#account")
        admin.fill("[name=username]", "labadmin")
        admin.fill("[name=password]", os.environ["ADMIN_PASSWORD"])
        admin.click("button[value=login]")
        admin.get_by_role("link", name="配送管理").click()
        row = admin.locator(".row", has_text=order_id)
        row.get_by_role("button", name="発送する").click()
        row.get_by_role("button", name="配達完了を記録").wait_for()
        buyer.reload()
        buyer.get_by_role("heading", name="配送履歴").wait_for()
        assert buyer.request.get(shipment_path, headers=headers).json()["status"] == "SHIPPED"
        assert not buyer.get_by_role("button", name="配達完了を記録").is_visible()

        row.get_by_role("button", name="配達完了を記録").click()
        row.wait_for(state="hidden")
        buyer.reload()
        buyer.get_by_role("heading", name="配送履歴").wait_for()
        detail = buyer.request.get(shipment_path, headers=headers).json()
        assert detail["tracking_number"].startswith("LAB-")
        assert [entry["status"] for entry in detail["history"]] == [
            "REGISTERED",
            "SHIPPED",
            "DELIVERED",
        ]
        buyer.locator(".badge", has_text="配達完了").first.wait_for()
        check_product_registration(admin, buyer, headers)
        check_image_retry(admin)
        admin.get_by_role("link", name="DB状態").click()
        admin.locator(".db-summary", has_text="取得成功 9 / 9").wait_for()
        assert "DELIVERED" in admin.inner_text('[data-store="shipping"]')
        admin.locator('[href="#databases/order/core_order"]').click()
        admin.locator(".db-data tbody tr").first.wait_for()
        admin.get_by_label("このページ内を検索").fill(order_id)
        admin.locator(".db-data tbody tr", has_text=order_id).click()
        assert order_id in admin.inner_text(".db-detail")
        assert "架空の住所" not in admin.inner_text(".db-detail")
        admin.get_by_role("columnheader", name="作成日時").wait_for()
        assert admin.locator(".db-data tbody tr").count() == 1
        admin.set_viewport_size({"width": 375, "height": 810})
        assert admin.evaluate("document.documentElement.scrollWidth<=innerWidth")
        admin.locator(".db-layout summary", has_text="product").click()
        admin.locator('[href="#databases/product/products"]').click()
        admin.locator(".db-data th", has_text="category").wait_for()
        admin.get_by_role("columnheader", name="_id", exact=True).wait_for()
        admin.get_by_role("columnheader", name="作成日時").wait_for()
        first_product = admin.locator(".db-data tbody tr").first
        first_product.click()
        product_row = json.loads(admin.inner_text(".db-detail pre"))
        created = datetime.fromisoformat(product_row["created"])
        displayed = created.astimezone(timezone(timedelta(hours=9))).strftime("%Y/%m/%d %H:%M:%S")
        assert first_product.get_by_role("cell").nth(1).inner_text() == displayed
        if admin.locator("[data-next]").is_enabled():
            admin.locator("[data-next]").click()
            admin.get_by_role("status").filter(has_text="2 ページ").wait_for()
            admin.get_by_role("button", name="再取得").click()
            admin.get_by_role("status").filter(has_text="1 ページ").wait_for()
        admin.locator(".db-back").click()
        admin.locator(".db-summary", has_text="取得成功 9 / 9").wait_for()
        admin.route("**/api/db-status/cart", lambda route: route.fulfill(status=503))
        admin.get_by_role("button", name="再取得").click()
        admin.locator(".db-summary", has_text="取得成功 8 / 9").wait_for()
        assert "取得失敗" in admin.inner_text('[data-store="cart"]')
        assert admin.evaluate("document.documentElement.scrollWidth<=innerWidth")
    finally:
        admin.close()


def check_purchase(page):
    page.locator(".card").first.wait_for()
    page.click("#account")
    page.fill("[name=recipient]", "テスト購入者")
    page.fill("[name=postal_code]", "123-4567")
    page.fill("[name=address]", "架空の住所")
    page.click("#address button")
    page.locator("[data-delete-address]").wait_for()
    page.click("nav a[href='#catalog']")
    page.fill("[name=q]", "Orbit")
    with page.expect_response("**/api/search/search?*") as result:
        page.click("#search button")
    assert result.value.ok
    page.locator(".card", has_text="Orbit").first.click()
    page.locator("#add button").wait_for()
    inventory_route = "**/api/inventory/stock?ids=*"
    page.route(inventory_route, lambda route: route.fulfill(status=503), times=1)
    page.reload()
    page.get_by_text("在庫を取得できません").wait_for()
    assert page.locator("#add button").is_disabled()
    page.reload()
    page.click("#add button")
    page.get_by_text("注文確認へ", exact=False).click()
    assert page.input_value("#checkout [name=address]") == "架空の住所"
    assert page.input_value("#checkout [name=recipient]") == "テスト購入者"
    page.select_option("[name=shipping_method]", "express")
    page.select_option("[name=payment_method]", "wallet")
    assert page.inner_text("#fee") == "¥600"
    page.click("#checkout button")
    page.get_by_role("heading", name="配送履歴").wait_for()
    assert "速達の送料" in page.inner_text(".receipt")
    assert "電子マネー" in page.inner_text(".receipt")


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    page = browser.new_page(locale="ja-JP", base_url="http://nginx")
    page.set_default_timeout(16000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: print(r.status, r.url) if r.status >= 400 else None)
    check_flow(page)
    page.locator(".card").first.wait_for()
    page.click("#account")
    page.fill("[name=username]", "browser-" + uuid.uuid4().hex[:12])
    page.fill("[name=password]", uuid.uuid4().hex)
    page.click("button[value=register]")
    check_purchase(page)
    shipping_route = "**/api/shipping/shipments?ids=*"
    page.route(shipping_route, lambda route: route.fulfill(status=503), times=1)
    page.reload()
    page.get_by_text("配送状況を取得できません。").wait_for()
    page.get_by_role("heading", name="注文詳細・配送状況").wait_for()
    page.reload()
    page.get_by_role("heading", name="配送履歴").wait_for()
    check_manual_shipping(browser, page)
    page.set_viewport_size({"width": 375, "height": 810})
    page.click("nav a[href='#catalog']")
    page.locator(".card").first.wait_for()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    browser.close()
    print("PASS browser")
