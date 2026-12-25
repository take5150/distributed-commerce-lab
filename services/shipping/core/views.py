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
    # GET では購入者本人か管理者かを確認し、他人の配送の有無を明かさない。
    # PATCH は route で管理者に限定し、配送登録は注文確定イベントに任せる。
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
    import json
    from shared.observations import page_offset, table_page

    if table != store.table:
        raise Http404
    start = page_offset(r)
    fields = [
        "id",
        "sk",
        "status",
        "version",
        "at",
        "owner",
        "shipping_method",
        "tracking_number",
        "body",
    ]
    event_fields = {"event": str, "event_id": str, "version": int}
    columns = ["created", *fields[:-1], "event", "event_id", "event_version"]
    pages = (
        aws("dynamodb")
        .get_paginator("scan")
        .paginate(
            TableName=store.table,
            ConsistentRead=True,
            ProjectionExpression=", ".join("#" + key for key in fields),
            ExpressionAttributeNames={"#" + key: key for key in fields},
            PaginationConfig={"PageSize": 100},
        )
    )
    items = (item for page in pages for item in page["Items"])

    def row(item):
        record = store.decode(item)
        if record["sk"].startswith("H#"):
            record["created"] = record.get("at")
        raw_body = record.pop("body", None)
        if not isinstance(raw_body, str):
            return record
        try:
            body = json.loads(raw_body)
        except ValueError:
            return record
        if isinstance(body, dict):
            data = body.get("data")
            if isinstance(data, dict) and isinstance(data.get("at"), str):
                record["created"] = data["at"]
            for field, kind in event_fields.items():
                value = body.get(field)
                if type(value) is kind:
                    record["event_version" if field == "version" else field] = value
        return record

    rows = [row(item) for item in items]
    registered = {record["id"]: record.get("at") for record in rows if record["sk"] == "H#0001"}
    for record in rows:
        if record["sk"] == "META":
            record["created"] = registered.get(record["id"])
    rows.sort(
        key=lambda record: (
            record.get("at") or record.get("created") or "",
            record["id"],
            record["sk"],
        ),
        reverse=True,
    )
    return table_page(columns, islice(rows, start, None))


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("shipments", shipments),
    path("shipments/manage", active_shipments),
    path("shipments/<str:pk>", detail),
]
