from django.http import Http404
from django.urls import path
from shared.http import route, Unavailable
from . import index


def ping():
    index.requests.head(index.index, timeout=3).raise_for_status()


@route("GET", "public")
def search(r):
    # 商品一覧は検索用の索引から取得する。原本の更新からイベントが反映されるまで旧価格が見えることがある。
    return index.search(r.GET)


@route("GET", "internal")
def db_status(r):
    response = index.requests.post(
        index.index + "/_count", json={"query": index.query({})}, timeout=3
    )
    response.raise_for_status()
    result = response.json()
    if result["_shards"]["failed"]:
        raise Unavailable()
    return {"検索対象の商品": result["count"]}


@route("GET", "internal")
def db_rows(r, table):
    from shared.observations import PAGE_SIZE, page_offset, table_page

    if table != "products":
        raise Http404
    columns = (
        "id name brand category price description version deleted attributes facets image".split()
    )
    start = page_offset(r)
    result = index.requests.post(
        index.index + "/_search",
        timeout=3,
        json={
            "_source": columns,
            "sort": [{"id": "asc"}],
            "from": start,
            "size": PAGE_SIZE + 1,
        },
    )
    result.raise_for_status()
    data = result.json()
    if data["timed_out"] or data["_shards"]["failed"]:
        raise Unavailable()
    return table_page(columns, (hit["_source"] for hit in data["hits"]["hits"]))


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("search", search),
]
