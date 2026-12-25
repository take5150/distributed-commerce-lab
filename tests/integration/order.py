import requests
import os
import uuid
import time


def test_order():
    h = {
        "Authorization": "Bearer "
        + requests.post(
            "http://user:8000/login",
            json={"username": "labadmin", "password": os.environ["ADMIN_PASSWORD"]},
        ).json()["token"],
        "Idempotency-Key": uuid.uuid4().hex,
    }
    pk = requests.post(
        "http://product:8000/products",
        headers=h,
        json={"name": "fixture", "price": 500, "category": "test"},
    ).json()["id"]
    requests.post(
        "http://inventory:8000/stock", headers=h, json={"id": pk, "quantity": 1}
    ).raise_for_status()

    def order():
        return requests.post(
            "http://order:8000/orders", headers=h, json={"address": "東京", "items": {pk: 1}}
        ).json()

    def wait(row):
        for _ in range(150):
            if row["state"] in ("CONFIRMED", "SHIPPING", "CANCELLED", "COMPLETED"):
                return row["state"]
            time.sleep(0.3)
            try:
                row = requests.get(
                    "http://order:8000/orders/" + row["id"], headers=h, timeout=3
                ).json()
            except requests.ConnectionError:
                continue
        raise AssertionError(row)

    a = order()
    assert a["id"] == order()["id"]
    assert wait(a) != "CANCELLED"
    h["Idempotency-Key"] = uuid.uuid4().hex
    assert wait(order()) == "CANCELLED"
    requests.delete("http://product:8000/products/" + pk, headers=h).raise_for_status()
