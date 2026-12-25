import pytest


@pytest.mark.django_db
def test_account(client):
    token = client.post("/register", {"username": "alice", "password": "12345678"}).json()["token"]
    assert client.get("/me").status_code == 403
    client.defaults["HTTP_AUTHORIZATION"] = "Bearer " + token
    assert client.post("/addresses", {"address": "東京"}).json()["address"] == "東京"
    assert client.get("/me").json()["username"] == "alice"
    response = client.post(
        "/addresses", {"address": "大阪", "recipient": "例", "postal_code": "123-4567"}
    )
    assert response.json()["recipient"] == "例"
    assert client.get("/addresses").json()[0]["postal_code"] == "123-4567"
