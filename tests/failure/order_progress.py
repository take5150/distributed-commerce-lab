import os
import sys
import time
import uuid

import requests


def wait_for(check, timeout=75):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except requests.ConnectionError:
            pass
        except requests.HTTPError as exc:
            if exc.response.status_code not in (502, 503):
                raise
        time.sleep(0.5)
    raise AssertionError(f"{action} did not finish for order {order_id}")


def api(path, method="GET", data=None):
    response = requests.request(
        method, f"http://nginx/api/{path}", json=data, headers=headers, timeout=5
    )
    response.raise_for_status()
    return response.json()


def metric(query):
    response = requests.get(
        "http://prometheus:9090/api/v1/query",
        params={"query": query},
        timeout=5,
    )
    response.raise_for_status()
    rows = response.json()["data"]["result"]
    return float(rows[0]["value"][1]) if rows else None


def paying_age():
    return metric('lab_order_oldest_state_seconds{mode="orchestration",state="PAYING"}')


def firing():
    response = requests.get("http://prometheus:9090/api/v1/alerts", timeout=5)
    response.raise_for_status()
    return any(
        row["state"] == "firing"
        and row["labels"]["alertname"] == "OrderSagaStalled"
        and row["labels"]["mode"] == "orchestration"
        and row["labels"]["state"] == "PAYING"
        for row in response.json()["data"]["alerts"]
    )


action, *args = sys.argv[1:]
order_id = args[0] if args else None
headers = {}
token = api(
    "user/login", "POST", {"username": "labadmin", "password": os.environ["ADMIN_PASSWORD"]}
)["token"]
headers["Authorization"] = f"Bearer {token}"

if action == "place":
    headers["Idempotency-Key"] = uuid.uuid4().hex
    product_id = api(
        "product/products", "POST", {"name": "recovery", "price": 500, "category": "test"}
    )["id"]
    api("inventory/stock", "POST", {"id": product_id, "quantity": 1})
    order_id = api("order/orders", "POST", {"address": "東京", "items": {product_id: 1}})["id"]
    print(order_id)
else:
    path = f"order/orders/{order_id}"
    if action == "stalled":
        restarted_after = int(args[1]) if len(args) > 1 else 0
        wait_for(
            lambda: api(path)["state"] == "PAYING"
            and (metric('process_start_time_seconds{job="order"}') or 0) >= restarted_after
            and (paying_age() or 0) >= 30
            and firing()
        )
    elif action == "recovered":
        wait_for(lambda: api(path)["state"] == "COMPLETED" and paying_age() == 0 and not firing())
        product_id = api(path)["items"][0]["id"]
        api(f"product/products/{product_id}", "DELETE")
    print(f"PASS {action} {order_id} PAYING age={paying_age()}")
