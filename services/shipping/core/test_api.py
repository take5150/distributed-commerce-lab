from .store import save, history
from shared.http import new_id
import time
import jwt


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
    assert set(row) == {"id", "status", "at"}
    assert client.get("/shipments", headers=auth(True)).json() == []
    save(pk, "SHIPPED", "customer")
    save(pk, "DELIVERED", "customer")
    assert all(row["id"] != pk for row in client.get(url, headers=auth(True)).json())
