"""Gateway経由で、許可した全ストアのデータ閲覧を確認する。"""

import os
from datetime import datetime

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
new_columns = {
    ("user", "auth_user"): {"is_superuser"},
    ("product", "products"): {"_id", "created"},
    ("product", "categories"): {"_id", "created"},
    ("objects", "objects"): {"ETag", "StorageClass"},
    ("shipping", "shipments"): {"created", "event", "event_id", "event_version"},
}
chronological = {
    ("user", "auth_user"): ("date_joined",),
    ("order", "core_order"): ("created",),
    ("product", "products"): ("created",),
    ("product", "categories"): ("created",),
    ("objects", "objects"): ("LastModified",),
    ("shipping", "shipments"): ("at", "created"),
}
event_columns = {"event", "event_id", "event_version"}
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
            {"username", "email", "first_name", "last_name", "address", "password", "body", "trace"}
        )
        assert new_columns.get((store, table), set()) <= columns
        if store == "product":
            assert all(isinstance(row["_id"], str) and row["_id"] for row in data["rows"])
        if table == "core_outbox":
            assert event_columns <= columns
        if table == "core_outbox" or store == "shipping":
            for row in data["rows"]:
                if row["event_id"] is not None:
                    assert isinstance(row["event_id"], str)
                    assert isinstance(row["event"], str)
                    assert isinstance(row["event_version"], int)
        if store == "order":
            assert "key" not in columns
        assert len(data["rows"]) <= catalog["pageSize"]
        assert all(set(row) == columns for row in data["rows"])
        rows = data["rows"]
        if data["more"]:
            assert len(data["rows"]) == catalog["pageSize"]
            second = session.get(url + "?page=2", timeout=8)
            second.raise_for_status()
            assert second.json()["columns"] == data["columns"]
            rows = rows + second.json()["rows"]
        if date_fields := chronological.get((store, table)):
            timestamps = (next((row[key] for key in date_fields if row[key]), None) for row in rows)
            dates = [datetime.fromisoformat(stamp) for stamp in timestamps if stamp]
            assert dates == sorted(dates, reverse=True), (store, table)
        print(store, table, len(data["rows"]), data["more"])
        checked += 1
assert checked == 18
print("PASS database explorer")
