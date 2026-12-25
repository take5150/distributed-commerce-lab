import requests
import uuid
import os
import time
import concurrent.futures

base = os.getenv("BASE_URL", "http://nginx")


def api(path, method="GET", data=None, **kwargs):
    res = requests.request(
        method, base + "/api/" + path, json=data, headers={**headers, **kwargs}, timeout=15
    )
    assert res.ok, (path, res.status_code, res.text[:200])
    return res.json()


headers = {}
headers["Authorization"] = (
    "Bearer "
    + api("user/login", "POST", dict(username="labadmin", password=os.environ["ADMIN_PASSWORD"]))[
        "token"
    ]
)


def wait_for(fn, limit=35):
    for _ in range(limit * 4):
        value = fn()
        if value:
            return value
        time.sleep(0.25)
    raise AssertionError("deadline exceeded")


def checkout(mode, scenario):
    name = "case" + uuid.uuid4().hex[:12]
    express = mode == "choreography"
    fee = 600 if express else 0
    options = {"shipping_method": "express", "payment_method": "wallet"} if express else {}
    pk = api(
        "product/products",
        "POST",
        dict(
            name=name,
            brand="Lab",
            description="検証用商品",
            category="実験",
            price=300,
            attributes={"color": "black"},
        ),
    )["id"]
    api("inventory/stock", "POST", dict(id=pk, quantity=2))

    def place():
        return api(
            "order/orders",
            "POST",
            dict(
                items={pk: 2},
                address="検証用住所",
                mode=mode,
                scenario=scenario,
                expected_total=600 + fee,
                **options,
            ),
            **{"Idempotency-Key": name},
        )

    row = place()
    assert row["shipping_fee"] == fee and row["items"][0]["brand"] == "Lab"
    assert place()["id"] == row["id"]
    path = "order/orders/" + row["id"]
    if os.getenv("FULL"):
        wait_for(lambda: api("search/search?q=" + name + "&min=200&max=400&attr.color=black"))
    api("product/products/" + pk, "PATCH", dict(price=500))
    success = scenario == "success"
    expected = ("COMPLETED", "SHIPPING") if os.getenv("FULL") else ("CONFIRMED", "COMPLETED")
    wait_for(lambda: api(path)["state"] in (expected if success else ("CANCELLED",)))
    assert api(path)["total"] == 600 + fee and api(path)["items"][0]["price"] == 300
    assert api("inventory/stock?ids=" + pk)[0]["available"] == (0 if success else 2)
    if success and os.getenv("FULL"):
        shipment = "shipping/shipments/" + row["id"]
        assert api(shipment)["status"] == "REGISTERED"
        assert api(shipment)["shipping_method"] == row["shipping_method"]
        for status in ["SHIPPED", "DELIVERED"]:
            api(shipment, "PATCH", dict(status=status))
        detail = api(shipment)
        assert len(detail["history"]) == 3 and detail["tracking_number"].startswith("LAB-")
        result = requests.post(
            base + "/graphql",
            headers=headers,
            json={"query": '{order(id:"' + row["id"] + '"){state shipping}}'},
        ).json()
        assert result["data"]["order"]["shipping"]["status"] == "DELIVERED", result
    api("product/products/" + pk, "DELETE")
    print("PASS", mode, scenario, flush=True)


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        tasks = [
            pool.submit(checkout, mode, scenario)
            for mode in ("orchestration", "choreography")
            for scenario in ("success", "failure", "timeout")
        ]
        for task in tasks:
            task.result()
