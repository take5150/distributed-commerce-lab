from django.http import Http404
from django.urls import path
from shared.http import route
from shared.events import aws
from . import store
from rest_framework.exceptions import NotFound


def ping():
    aws("dynamodb").describe_table(TableName=store.table)


@route("GET")
def shipments(r):
    return store.many(r.actor["sub"], r.GET["ids"].split(",") if r.GET.get("ids") else [])


@route("GET", "admin")
def active_shipments(r):
    return store.active()


@route("GET PATCH", "write")
def detail(r, pk):
    from shared.http import identity

    actor = identity(r)
    row = store.get(pk)
    if not row or not (actor["admin"] or actor["sub"] == row["owner"]):
        raise NotFound()
    if r.method == "PATCH":
        if r.data["status"] not in ("SHIPPED", "DELIVERED"):
            raise store.ValidationError()
        return store.save(pk, r.data["status"], row["owner"])
    return {**row, "history": store.history(pk)}


@route("GET", "internal")
def db_status(r):
    from collections import Counter

    counts: Counter[str] = Counter()
    pages = (
        aws("dynamodb")
        .get_paginator("scan")
        .paginate(
            TableName=store.table,
            ProjectionExpression="sk, #status",
            ExpressionAttributeNames={"#status": "status"},
        )
    )
    for page in pages:
        for item in page["Items"]:
            key = item["sk"]["S"]
            if key == "META":
                counts[item["status"]["S"]] += 1
            elif key.startswith("OUT#"):
                counts["未送信イベント"] += 1
            elif key.startswith("H#"):
                counts["履歴"] += 1
    return {
        "配送": sum(counts[k] for k in ("REGISTERED", "SHIPPED", "DELIVERED")),
        "未送信イベント": 0,
        "履歴": 0,
        **counts,
    }


@route("GET", "internal")
def db_rows(r, table):
    from itertools import islice
    from shared.observations import page_offset, table_page

    if table != store.table:
        raise Http404
    start = page_offset(r)
    columns = ["id", "sk", "status", "version", "at", "owner"]
    pages = (
        aws("dynamodb")
        .get_paginator("scan")
        .paginate(
            TableName=store.table,
            ProjectionExpression=", ".join("#" + key for key in columns),
            ExpressionAttributeNames={"#" + key: key for key in columns},
            PaginationConfig={"PageSize": 100},
        )
    )
    items = (item for page in pages for item in page["Items"])
    return table_page(columns, (store.decode(item) for item in islice(items, start, None)))


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("shipments", shipments),
    path("shipments/manage", active_shipments),
    path("shipments/<str:pk>", detail),
]
