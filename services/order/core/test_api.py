from .views import snapshot


def test_snapshot(monkeypatch):
    item = {"price": 100, "name": "PC", "id": "1"}
    monkeypatch.setattr("core.views.call", lambda *a: [item])
    rows = snapshot({"1": 2})
    item["price"] = 200
    assert rows[0]["price"] == 100
