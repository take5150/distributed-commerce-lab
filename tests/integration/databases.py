"""Gateway経由で、許可した全ストアのデータ閲覧を確認する。"""

import os

import requests

base = "http://nginx/api/"
session = requests.Session()
login = session.post(
    base + "user/login",
    json={"username": "labadmin", "password": os.environ["ADMIN_PASSWORD"]},
    timeout=5,
)
login.raise_for_status()
session.headers["Authorization"] = "Bearer " + login.json()["token"]
catalog = session.get(base + "db-catalog", timeout=5).json()
assert len(catalog["stores"]) == 9
checked = 0
for store, source in catalog["stores"].items():
    for table in source["tables"]:
        url = base + f"db-rows/{store}/{table}"
        response = session.get(url, timeout=8)
        response.raise_for_status()
        assert "no-store" in response.headers["Cache-Control"]
        data = response.json()
        columns = set(data["columns"])
        assert columns and not columns.intersection(
            {"username", "email", "address", "password", "body", "trace"}
        )
        if store == "order":
            assert "key" not in columns
        assert len(data["rows"]) <= catalog["pageSize"]
        assert all(set(row) == columns for row in data["rows"])
        if data["more"]:
            assert len(data["rows"]) == catalog["pageSize"]
            second = session.get(url + "?page=2", timeout=8)
            second.raise_for_status()
            assert second.json()["columns"] == data["columns"]
        print(store, table, len(data["rows"]), data["more"])
        checked += 1
assert checked == 18
print("PASS database explorer")
