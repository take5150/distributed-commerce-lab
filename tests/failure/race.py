"""8利用者が同時に最後の1点を購入する。"""

import os
import requests
import time
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor

url = "http://nginx/api/"


def post(path, body, headers=None):
    response = requests.post(url + path, json=body, headers=headers, timeout=20)
    response.raise_for_status()
    return response.json()


admin = {
    "Authorization": "Bearer "
    + post("user/login", {"username": "labadmin", "password": os.environ["ADMIN_PASSWORD"]})[
        "token"
    ]
}
pk = post(
    "product/products", dict(name="race-" + uuid.uuid4().hex, category="test", price=100), admin
)["id"]
post("inventory/stock", dict(id=pk, quantity=1), admin)
gate = threading.Barrier(8, timeout=30)


def buyer(i):
    token = post(
        "user/register", dict(username="race-" + uuid.uuid4().hex, password=uuid.uuid4().hex)
    )["token"]
    h = {"Authorization": "Bearer " + token, "Idempotency-Key": "last-unit"}
    gate.wait()
    order = post(
        "order/orders",
        dict(items={pk: 1}, address="テスト町", mode=os.getenv("MODE", "orchestration")),
        h,
    )
    for _ in range(100):
        state = requests.get(url + "order/orders/" + order["id"], headers=h, timeout=10).json()[
            "state"
        ]
        if state in ("COMPLETED", "CANCELLED"):
            return state
        time.sleep(0.35)
    raise AssertionError(order["id"])


with ThreadPoolExecutor(max_workers=8) as pool:
    states = list(pool.map(buyer, range(8)))
stock = requests.get(url + "inventory/stock", params={"ids": pk}, timeout=10).json()[0]
assert (
    states.count("COMPLETED") == 1 and states.count("CANCELLED") == 7 and stock["available"] == 0
), (states, stock)
requests.delete(url + "product/products/" + pk, headers=admin, timeout=10).raise_for_status()
print("PASS", os.getenv("MODE"), states, stock["available"])
