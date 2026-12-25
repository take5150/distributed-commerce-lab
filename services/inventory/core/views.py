from django.db.models import F, Sum
from django.urls import path
from shared.http import route, ValidationError
from .models import Stock, Reservation
from .stock import change


@route("GET POST PATCH", "write")
def stock(r):
    # 商品画面の GET は表示時点の残数を返す。購入までに残数が変わり得るため、引当時に改めて判定する。
    if r.method == "GET":
        rows = Stock.objects.all()
        if "ids" in r.GET:
            rows = rows.filter(pk__in=r.GET["ids"].split(","))
        return list(rows.values()[:200])
    pk = r.data["id"]
    n = int(r.data["quantity"])
    if n < 0 or n > 10000000:
        raise ValidationError()
    changes = {}
    if "low_stock_threshold" in r.data:
        threshold = int(r.data["low_stock_threshold"])
        if not 0 <= threshold <= 10000000:
            raise ValidationError("残りわずかの基準は0〜10000000点です")
        changes["low_stock_threshold"] = threshold
    if r.method == "POST":
        _, created = Stock.objects.get_or_create(id=pk, defaults={"available": n, **changes})
        if not created:
            raise ValidationError("登録済み")
    else:
        rows = Stock.objects.filter(pk=pk)
        if "version" in r.data:
            rows = rows.filter(version=r.data["version"])
        if not rows.update(available=F("available") + n, version=F("version") + 1, **changes):
            raise ValidationError("競合または未登録")
    return Stock.objects.values().get(pk=pk)


@route("POST", "internal")
def reserve(r, action):
    return {"state": change(action, r.data["id"], r.data["items"])}


@route("GET", "internal")
def db_status(r):
    from shared.observations import state_counts
    from shared.outbox import Outbox

    states = state_counts(Reservation)
    return {
        "商品数": Stock.objects.count(),
        "補充候補": Stock.objects.filter(available__lte=F("low_stock_threshold")).count(),
        "在庫合計": Stock.objects.aggregate(n=Sum("available", default=0))["n"],
        "引当": sum(states.values()),
        "未送信イベント": Outbox.objects.filter(sent=None).count(),
        **states,
    }


@route("GET", "internal")
def db_rows(r, table):
    from shared.observations import model_page
    from shared.outbox import Receipt, outbox_page

    if table == "core_outbox":
        return outbox_page(r)
    return model_page(
        r,
        table,
        {
            "core_stock": (Stock, "id available low_stock_threshold version", "id"),
            "core_reservation": (Reservation, "id state items", "id"),
            "core_receipt": (Receipt, "id", "id"),
        },
    )


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("stock", stock),
    path("internal/<str:action>", reserve),
]
