import requests
import time
import statistics
import grpc
import json
import inventory_pb2 as pb
from inventory_pb2_grpc import InventoryStub

base = "http://nginx"
session = requests.Session()


def get(path):
    res = session.get(path, timeout=5)
    res.raise_for_status()
    return res


ids = [p["id"] for p in get(base + "/api/product/products").json()[:10]]
assert ids, "make seed を実行してください"
rpc = InventoryStub(grpc.insecure_channel("inventory:50051"))


def measure(label, fn):
    times = []
    for i in range(23):
        start = time.perf_counter()
        size = fn()
        if i >= 3:
            times.append((time.perf_counter() - start) * 1000)
    print(label, "median_ms", round(statistics.median(times), 3), "response_bytes", size)


measure("rest_stock", lambda: len(get("http://inventory:8000/stock?ids=" + ids[0]).content))
measure("grpc_stock", lambda: rpc.Get(pb.Lookup(ids=ids[:1]), timeout=3).ByteSize())
measure(
    "rest_composition",
    lambda: sum(
        len(get(base + "/api/" + path + "?ids=" + ",".join(ids)).content)
        for path in ["product/products", "inventory/stock"]
    ),
)


def graph(batch):
    res = session.post(
        base + "/graphql",
        json={
            "query": "{products(ids:"
            + json.dumps(ids)
            + ",batch:"
            + json.dumps(batch)
            + "){id name price available}}"
        },
        timeout=8,
    )
    assert len(res.json()["data"]["products"]) == len(ids)
    return len(res.content)


measure("graphql_batch", lambda: graph(True))
measure("graphql_n_plus_one", lambda: graph(False))
