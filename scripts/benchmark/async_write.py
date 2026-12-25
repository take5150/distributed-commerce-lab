import requests
import uuid
import time
import os
import statistics

session = requests.Session()
url = "http://nginx/api/"
token = session.post(
    url + "user/login", json={"username": "labadmin", "password": os.environ["ADMIN_PASSWORD"]}
).json()["token"]
session.headers["Authorization"] = "Bearer " + token
sync = []
async_visible = []
for _ in range(5):
    name = "bench" + uuid.uuid4().hex
    t = time.perf_counter()
    pk = session.post(
        url + "product/products", json=dict(name=name, category="test", price=10)
    ).json()["id"]
    assert session.get(url + "product/products/" + pk).json()["name"] == name
    sync.append(time.perf_counter() - t)
    while not session.get(url + "search/search", params={"q": name}).json():
        if time.perf_counter() - t > 20:
            raise TimeoutError()
        time.sleep(0.05)
    async_visible.append(time.perf_counter() - t)
    session.delete(url + "product/products/" + pk).raise_for_status()
print(
    "write + read median (ms)",
    statistics.median(sync) * 1000,
    "write to search median (ms)",
    statistics.median(async_visible) * 1000,
)
