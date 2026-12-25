import time
from unittest.mock import Mock

import jwt

from shared.http import KEY, new_id
from .store import encode, history, save


def test_duplicate():
    pk = new_id()
    save(pk, "REGISTERED", "test")
    save(pk, "REGISTERED", "test")
    assert len(history(pk)) == 1


def test_admin_shipment_list(client, settings):
    pk = new_id()
    save(pk, "REGISTERED", "customer")

    def auth(admin):
        token = jwt.encode(
            {"sub": "operator", "admin": admin, "exp": int(time.time()) + 60},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        return {"Authorization": "Bearer " + token}

    url = "/shipments/manage"
    assert client.get(url).status_code == 403
    assert client.get(url, headers=auth(False)).status_code == 403
    response = client.get(url, headers=auth(True))
    assert response.status_code == 200
    row = next(row for row in response.json() if row["id"] == pk)
    assert row["status"] == "REGISTERED"
    assert row["shipping_method"] == "standard"
    assert set(row) == {"id", "status", "at", "shipping_method"}
    assert client.get("/shipments", headers=auth(True)).json() == []
    save(pk, "SHIPPED", "customer")
    save(pk, "DELIVERED", "customer")
    assert all(row["id"] != pk for row in client.get(url, headers=auth(True)).json())


def test_db_rows_shows_pending_event_metadata(client, monkeypatch):
    dynamodb = Mock()
    dynamodb.get_paginator.return_value.paginate.return_value = [
        {
            "Items": [
                encode({"id": "order", "sk": "META", "version": 2, "at": "2026-12-25T03:00:00Z"}),
                encode(
                    {
                        "id": "order",
                        "sk": "OUT#1",
                        "body": '{"event":"ShippingRegistered","event_id":"message","version":1,'
                        '"data":{"owner":"customer","at":"2026-12-25T02:00:00Z"},'
                        '"trace":{"traceparent":"internal"}}',
                    }
                ),
                encode({"id": "order", "sk": "OUT#2", "body": "invalid"}),
            ]
        },
        {"Items": [encode({"id": "order", "sk": "H#0001", "at": "2026-12-25T01:00:00Z"})]},
    ]
    monkeypatch.setattr("core.views.aws", lambda service: dynamodb)

    response = client.get("/internal/db-rows/shipments", headers={"X-Service-Key": KEY})
    assert response.status_code == 200
    current, pending, history_row, invalid = response.json()["rows"]
    assert current["version"] == 2
    assert current["created"] == history_row["created"] == "2026-12-25T01:00:00Z"
    assert current["event"] is None
    assert pending == {
        "created": "2026-12-25T02:00:00Z",
        "id": "order",
        "sk": "OUT#1",
        "status": None,
        "version": None,
        "at": None,
        "owner": None,
        "shipping_method": None,
        "tracking_number": None,
        "event": "ShippingRegistered",
        "event_id": "message",
        "event_version": 1,
    }
    assert invalid["event_id"] is None
    assert invalid["created"] is None
