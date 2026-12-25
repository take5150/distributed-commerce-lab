from django.db.models import F
from django.urls import path
from shared.http import route, ValidationError
from .models import Stock
from .stock import change


@route("GET POST PATCH", "write")
def stock(r):
    if r.method == "GET":
        rows = Stock.objects.all()
        if "ids" in r.GET:
            rows = rows.filter(pk__in=r.GET["ids"].split(","))
        return list(rows.values()[:200])
    pk = r.data["id"]
    n = int(r.data["quantity"])
    if n < 0 or n > 10000000:
        raise ValidationError()
    if r.method == "POST":
        _, created = Stock.objects.get_or_create(id=pk, defaults={"available": n})
        if not created:
            raise ValidationError("登録済み")
    else:
        rows = Stock.objects.filter(pk=pk)
        if "version" in r.data:
            rows = rows.filter(version=r.data["version"])
        if not rows.update(available=F("available") + n, version=F("version") + 1):
            raise ValidationError("競合または未登録")
    return Stock.objects.values().get(pk=pk)


@route("POST", "internal")
def reserve(r, action):
    return {"state": change(action, r.data["id"], r.data["items"])}


routes = [path("stock", stock), path("internal/<str:action>", reserve)]
