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


routes = [path("shipments", shipments), path("shipments/<str:pk>", detail)]
