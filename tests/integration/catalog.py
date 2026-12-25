import requests
import os
import uuid

user = "http://user:8000/"
product = "http://product:8000/"


def test_catalog():
    auth = requests.post(
        user + "login", json={"username": "labadmin", "password": os.environ["ADMIN_PASSWORD"]}
    ).json()
    h = {"Authorization": "Bearer " + auth["token"]}
    p = {
        "name": "test-" + uuid.uuid4().hex,
        "category": "test",
        "attributes": {"author": "test"},
        "price": 300,
    }
    assert requests.post(product + "products", json=p).status_code == 403
    url = (
        product + "products/" + requests.post(product + "products", json=p, headers=h).json()["id"]
    )
    assert requests.patch(url, json={"price": 400}, headers=h).json()["price"] == 400
    assert requests.get(url).json()["attributes"] == p["attributes"]
    assert requests.delete(url, headers=h).ok
    assert requests.get(url).status_code == 404
