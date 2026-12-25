from . import schema


def test_batch(monkeypatch):
    calls = []

    def fetch(service, path):
        calls.append(service)
        if service == "inventory":
            return []
        return [dict(name="p", id=str(i), price=1, attributes={}, category="pc") for i in range(4)]

    monkeypatch.setattr(schema, "call", fetch)
    assert len(schema.products()) == 4 and len(calls) == 2
    calls.clear()
    schema.products(batch=False)
    assert len(calls) == 5


def test_boundary(client):
    assert client.post("/api/inventory/internal/reserve").status_code == 404
    assert client.get("/api/order/orders").status_code == 401
