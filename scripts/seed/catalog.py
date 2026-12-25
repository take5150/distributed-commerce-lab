import requests
import os

base = "http://nginx/api/"
auth = requests.post(
    base + "user/login",
    json={"username": "labadmin", "password": os.environ["ADMIN_PASSWORD"]},
    timeout=10,
)
auth.raise_for_status()
h = {"Authorization": "Bearer " + auth.json()["token"]}
items = [
    (
        "Orbit ノートPC 14",
        "PC",
        128000,
        dict(cpu="8-core", memory="16 GB", storage="512 GB", color="silver"),
    ),
    ("Field ポケットTシャツ", "衣服", 3600, dict(size="M", material="Cotton", color="blue")),
    (
        "分散システム入門",
        "書籍",
        3200,
        dict(author="Lab Books", publisher="Lab Press", isbn="LAB-001"),
    ),
    (
        "Atlas ノートPC 16",
        "PC",
        184000,
        dict(cpu="12-core", memory="32 GB", storage="1 TB", color="black"),
    ),
    ("Loop ロングTシャツ", "衣服", 5400, dict(size="L", material="Linen", color="orange")),
    (
        "データベース設計ノート",
        "書籍",
        2800,
        dict(author="Lab Books", publisher="Lab Press", isbn="LAB-002"),
    ),
]
for name, category, price, attrs in items:
    products = requests.get(base + "product/products", params={"q": name}, timeout=10).json()
    if not products:
        res = requests.post(
            base + "product/products",
            headers=h,
            json=dict(name=name, category=category, price=price, attributes=attrs),
            timeout=10,
        )
        res.raise_for_status()
        products = [res.json()]
    pk = products[0]["id"]
    if not requests.get(base + "inventory/stock", params={"ids": pk}, timeout=10).json():
        requests.post(
            base + "inventory/stock", headers=h, json={"id": pk, "quantity": 100}, timeout=10
        ).raise_for_status()
    print(name, pk)
