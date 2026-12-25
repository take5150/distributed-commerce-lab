import os
import requests
import base64
import uuid

base = "http://nginx/api/"


def login(admin):
    path = "user/login" if admin else "user/register"
    a = requests.post(
        base + path,
        json=dict(
            username="labadmin" if admin else uuid.uuid4().hex,
            password=os.environ["ADMIN_PASSWORD"] if admin else uuid.uuid4().hex,
        ),
    )
    return {"Authorization": "Bearer " + a.json()["token"]}


h = login(True)
other = login(False)
url = base + "product/products"
pk = requests.post(
    url, headers=h, json={"name": "image-test", "price": 20, "category": "test"}
).json()["id"]
image_url = url + "/" + pk + "/image"
png = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
)
files = {"file": ("test.png", png, "image/png")}
assert requests.post(image_url, headers=other, files=files).status_code == 403
res = requests.post(image_url, headers=h, files=files)
res.raise_for_status()
image_key = res.json()["image"]
asset = base + "product/images/" + image_key
assert requests.get(asset).content == png
page = 1
while True:
    response = requests.get(
        base + "db-rows/objects/objects", params={"page": page}, headers=h, timeout=8
    )
    response.raise_for_status()
    data = response.json()
    image = next((row for row in data["rows"] if row["Key"] == image_key), None)
    if image:
        assert image["Size"] == len(png)
        assert image["ETag"]
        assert image["StorageClass"] == "STANDARD"
        break
    assert data["more"], image_key
    page += 1
assert requests.delete(image_url, headers=h).ok
assert requests.get(asset).status_code == 404
requests.post(base + "inventory/stock", headers=h, json=dict(id=pk, quantity=1)).raise_for_status()
order = requests.post(
    base + "order/orders",
    headers={**h, "Idempotency-Key": uuid.uuid4().hex},
    json=dict(address="テスト", items={pk: 1}),
).json()
order_url = base + "order/orders/" + order["id"]
assert requests.get(order_url, headers=other).status_code == 404
assert requests.delete(order_url, headers=h).json()["state"] == "CANCELLED"
assert requests.get(base + "inventory/stock?ids=" + pk).json()[0]["available"] == 1
requests.delete(url + "/" + pk, headers=h).raise_for_status()
print("PASS image, ownership, cancellation")
