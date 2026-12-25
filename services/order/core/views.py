from django.urls import path
from django.shortcuts import get_object_or_404
from django.db import transaction
from shared.http import call, route, ValidationError
from .models import Order
from .saga import begin, cancel


def snapshot(qty):
    if (
        not isinstance(qty, dict)
        or not 1 <= len(qty) <= 50
        or any(type(v) is not int or not 1 <= v <= 999 for v in qty.values())
    ):
        raise ValidationError("数量不正")
    from urllib.parse import urlencode

    rows = call("product", "products?" + urlencode({"ids": ",".join(qty)}))
    if {x["id"] for x in rows} != set(qty):
        raise ValidationError("不明な商品")
    return [
        {"id": p["id"], "name": p["name"], "price": p["price"], "quantity": qty[p["id"]]}
        for p in rows
    ]


@route("GET POST")
def orders(r):
    """Gateway 経由では /api/order/orders から、このサービスの /orders に届く。"""
    # @route が転送された JWT を検証し、購入者を r.actor に設定してから本体を呼ぶ。
    owner = r.actor["sub"]
    rows = Order.objects.filter(owner=owner)
    if r.method == "GET":
        return list(rows.order_by("-created").values()[:100])
    key = r.headers.get("Idempotency-Key", "").strip()
    if not 1 <= len(key) <= 100:
        raise ValidationError("Idempotency-Key が必要です")
    existing = rows.filter(key=key).values().first()
    if existing:
        return existing
    # Product API の単価を注文に固定する。検索結果やカートの価格は注文額に使わない。
    items = snapshot(r.data["items"])
    address = r.data["address"].strip()
    mode = r.data.get("mode", "orchestration")
    scenario = r.data.get("scenario", "success")
    if (
        mode not in ("orchestration", "choreography")
        or scenario not in ("success", "failure", "timeout")
        or not 1 <= len(address) <= 300
    ):
        raise ValidationError()
    with transaction.atomic():
        order, created = Order.objects.get_or_create(
            owner=owner,
            key=key,
            defaults=dict(
                items=items,
                total=sum(i["price"] * i["quantity"] for i in items),
                address=address,
                mode=mode,
                scenario=scenario,
            ),
        )
        if created:
            # 注文の新規作成と OrderCreated の登録を同じトランザクションで確定する。
            begin(order)
    return rows.values().get(pk=order.pk)


@route("GET DELETE")
def detail(r, pk):
    rows = Order.objects.filter(owner=r.actor["sub"])
    if r.method == "DELETE":
        with transaction.atomic():
            cancel(get_object_or_404(rows.select_for_update(), pk=pk))
    return get_object_or_404(rows.values(), pk=pk)


@route("GET", "internal")
def db_status(r):
    from shared.observations import state_counts
    from shared.outbox import Outbox

    states = state_counts(Order)
    return {
        "注文": sum(states.values()),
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
            "core_order": (
                Order,
                "id state total mode scenario owner created updated items",
                "-created id",
            ),
            "core_receipt": (Receipt, "id", "id"),
        },
    )


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("orders", orders),
    path("orders/<uuid:pk>", detail),
]
