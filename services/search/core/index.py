import os
import requests

index = os.environ["SEARCH_URL"] + "/products"


def init():
    extra = {"brand": {"type": "text"}, "description": {"type": "text"}}
    if requests.head(index, timeout=4).status_code == 404:
        requests.put(
            index,
            timeout=15,
            json={
                "settings": {"number_of_shards": 1, "number_of_replicas": 0},
                "mappings": {
                    "properties": {
                        **extra,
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
    else:
        requests.put(index + "/_mapping", json={"properties": extra}, timeout=10).raise_for_status()


def project(body):
    # 商品属性を「名前=値」にそろえ、query が属性名と値の組み合わせを完全一致で検索できるようにする。
    product = body["data"]
    facets = [f"{key}={value}" for key, value in product.get("attributes", {}).items()]
    # 商品の版を OpenSearch に渡し、重複や逆順のイベントで索引が戻るのを防ぐ。
    response = requests.put(
        index + "/_doc/" + product["id"],
        json={**product, "facets": facets},
        params={"version_type": "external", "version": product["version"]},
        timeout=5,
    )
    # external では同じ版や古い版が競合になる。索引は既にその版以上なので処理済みとして受信を終える。
    if response.status_code == 409:
        return
    response.raise_for_status()


def query(params):
    # 指定された条件をすべて満たす商品に絞り、条件なしでも削除済みの商品は除外する。
    # キーワードは複数の項目にまたがって検索し、商品名やブランドの一致を高く評価する。
    clauses = []
    if params.get("q"):
        clauses.append(
            {
                "multi_match": {
                    "query": params["q"],
                    "fields": ["name^3", "brand^2", "description"],
                    "type": "cross_fields",
                    "operator": "and",
                }
            }
        )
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
    # 価格が同じ商品でも表示順が安定するよう、価格順を指定したときは ID を第2の並び順にする。
    body = {"size": 200, "query": query(params)}
    if params.get("sort") in ("asc", "desc"):
        body["sort"] = [{"price": params["sort"]}, {"id": "asc"}]
    response = requests.post(index + "/_search", json=body, timeout=4)
    response.raise_for_status()
    return [hit["_source"] for hit in response.json()["hits"]["hits"]]
