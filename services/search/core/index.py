import os
import requests

index = os.environ["SEARCH_URL"] + "/products"


def init():
    if requests.head(index, timeout=4).status_code == 404:
        requests.put(
            index,
            timeout=15,
            json={
                "settings": {"number_of_shards": 1, "number_of_replicas": 0},
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"},
                        "name": {"type": "text"},
                        "category": {"type": "keyword"},
                        "price": {"type": "long"},
                        "facets": {"type": "keyword"},
                        "attributes": {"type": "object", "enabled": False},
                        "deleted": {"type": "boolean"},
                    }
                },
            },
        ).raise_for_status()


def project(body):
    doc = body["data"]
    fields = [k + "=" + str(v) for k, v in doc.get("attributes", {}).items()]
    response = requests.put(
        index + "/_doc/" + doc["id"],
        json={**doc, "facets": fields},
        params={"version_type": "external", "version": doc["version"]},
        timeout=5,
    )
    if response.status_code != 409:
        response.raise_for_status()


def query(params):
    clauses = []
    if params.get("q"):
        clauses.append({"match": {"name": {"query": params["q"], "operator": "and"}}})
    if params.get("category"):
        clauses.append({"term": {"category": params["category"]}})
    price = {op: int(params[k]) for k, op in [("min", "gte"), ("max", "lte")] if params.get(k)}
    if price:
        clauses.append({"range": {"price": price}})
    for k, v in params.items():
        if k.startswith("attr."):
            clauses.append({"term": {"facets": k[5:] + "=" + v}})
    return {"bool": {"must": clauses, "must_not": [{"term": {"deleted": True}}]}}


def search(params):
    response = requests.post(
        index + "/_search", json={"size": 200, "query": query(params)}, timeout=4
    )
    response.raise_for_status()
    return [hit["_source"] for hit in response.json()["hits"]["hits"]]
