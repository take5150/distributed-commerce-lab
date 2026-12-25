from . import dependencies, schema


def test_batch(monkeypatch):
    calls = []

    def fetch(service, path, **kwargs):
        calls.append(service)
        if service == "inventory":
            return []
        return [dict(name="p", id=str(i), price=1, attributes={}, category="pc") for i in range(4)]

    monkeypatch.setattr(schema, "call", fetch)
    assert len(schema.products()) == 4 and len(calls) == 2
    calls.clear()
    schema.products(batch=False)
    assert len(calls) == 5


def test_graphql_inventory_failure(client, monkeypatch):
    def fetch(service, path, **kwargs):
        if service == "inventory":
            assert 0 < kwargs["timeout"] <= dependencies.OPTIONAL_TIMEOUT
            raise dependencies.Unavailable()
        return [dict(name="p", id="1", price=1, attributes={}, category="pc")]

    monkeypatch.setattr(schema, "call", fetch)
    response = client.post(
        "/graphql",
        {"query": "{ products { id available availableQuantity } }"},
        content_type="application/json",
    )
    assert response.json() == {
        "data": {"products": [{"id": "1", "available": 0, "availableQuantity": None}]}
    }


def test_graphql_shipping_bulkhead(client, monkeypatch):
    def fetch(service, path, **kwargs):
        assert service == "order"
        return [dict(id="1", state="CONFIRMED", total=100, items=[])]

    monkeypatch.setattr(schema, "identity", lambda request: {})
    monkeypatch.setattr(schema, "call", fetch)
    slots = dependencies.optional_slots["shipping"]
    with slots, slots:
        response = client.post(
            "/graphql",
            {"query": "{ orders { id shipping shippingUnavailable } }"},
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer fixture",
        )
    assert response.json() == {
        "data": {"orders": [{"id": "1", "shipping": None, "shippingUnavailable": True}]}
    }


def test_inventory_rest_uses_the_same_bulkhead(client):
    slots = dependencies.optional_slots["inventory"]
    with slots, slots:
        assert client.get("/api/inventory/stock?ids=1").status_code == 503


def test_boundary(client):
    assert client.post("/api/inventory/internal/reserve").status_code == 404
    assert client.get("/api/order/orders").status_code == 401


def test_public_flow(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.content.decode()
    assert 'href="#flow">システム全体図' in html
    assert 'id="flow-case"' in html and 'id="flow-mode"' in html


def test_db_status(client, monkeypatch):
    from . import views

    url = "/api/db-status/order"
    assert client.get(url).status_code == 401
    assert client.get("/api/order/internal/db-status").status_code == 404
    monkeypatch.setattr(views, "identity", lambda r: {"admin": False})
    assert client.get(url).status_code == 403
    monkeypatch.setattr(views, "identity", lambda r: {"admin": True})
    assert client.post(url).status_code == 405
    assert client.get("/api/db-status/gateway").status_code == 404

    def fetch(service, path, timeout):
        if service == "order":
            raise views.Unavailable()
        assert (service, path) == ("product", "internal/image-status")
        return {"画像": 0}

    monkeypatch.setattr(views, "call", fetch)
    assert client.get(url).status_code == 503
    assert client.get("/api/db-status/objects").json() == {"画像": 0}


def test_db_rows(client, monkeypatch):
    from . import views

    url = "/api/db-rows/order/core_order"
    assert client.get(url).status_code == 401
    monkeypatch.setattr(views, "identity", lambda r: {"admin": False})
    assert client.get(url).status_code == 403
    assert client.get("/api/db-catalog").status_code == 403
    monkeypatch.setattr(views, "identity", lambda r: {"admin": True})
    assert client.post(url).status_code == 405
    assert client.get("/api/db-rows/order/auth_user").status_code == 404
    assert client.get("/api/db-rows/product/objects").status_code == 404
    assert client.get(url + "?page=-1").status_code == 400

    def fetch(service, path, timeout):
        assert (service, path) == ("order", "internal/db-rows/core_order?page=2")
        return {"columns": ["id"], "rows": [], "more": False}

    monkeypatch.setattr(views, "call", fetch)
    result = client.get(url + "?page=2&fields=address")
    assert result.json()["rows"] == [] and "no-store" in result["Cache-Control"]
