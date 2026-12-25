from django.urls import path
from rest_framework import serializers
from django.shortcuts import get_object_or_404
from django.db import transaction
from shared.http import call, route, ValidationError
from .models import Order
from .saga import begin, cancel


SHIPPING_FEES = {"standard": 0, "express": 600}
PAYMENT_METHODS = ("card", "wallet")


class Checkout(serializers.Serializer):
    address = serializers.CharField(max_length=300)
    recipient = serializers.CharField(max_length=80, allow_blank=True, default="")
    postal_code = serializers.RegexField(
        r"^[0-9]{3}-?[0-9]{4}$",
        allow_blank=True,
        default="",
        error_messages={"invalid": "郵便番号は123-4567の形式で入力してください"},
    )
    shipping_method = serializers.ChoiceField(choices=list(SHIPPING_FEES), default="standard")
    payment_method = serializers.ChoiceField(choices=PAYMENT_METHODS, default="card")
    mode = serializers.ChoiceField(
        choices=("orchestration", "choreography"), default="orchestration"
    )
    scenario = serializers.ChoiceField(choices=("success", "failure", "timeout"), default="success")


@route("GET")
def options(r):
    return {"shipping_fees": SHIPPING_FEES, "payment_methods": PAYMENT_METHODS}


def snapshot(qty):
    # 購入時点の商品名と単価を明細に固定する。後で商品価格が変わっても注文時の内訳を表示できる。
    if (
        not isinstance(qty, dict)
        or not 1 <= len(qty) <= 50
        or any(type(v) is not int or not 1 <= v <= 999 for v in qty.values())
    ):
        raise ValidationError("数量不正")
    from urllib.parse import urlencode

    rows = call("product", "products?" + urlencode({"ids": ",".join(qty)}))
    # 削除済みなどで返らない商品があれば、残った明細だけで合計を計算して注文を進めない。
    if {x["id"] for x in rows} != set(qty):
        raise ValidationError("不明な商品")
    return [
        {
            "id": p["id"],
            "name": p["name"],
            "brand": p.get("brand", ""),
            "category": p.get("category", ""),
            "price": p["price"],
            "quantity": qty[p["id"]],
            "line_total": p["price"] * qty[p["id"]],
        }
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
    # 応答を受け取れずに再送された場合は、再度の価格照会より先に前回の結果を返す。
    existing = rows.filter(key=key).values().first()
    if existing:
        return existing
    # Product API の単価を注文に固定する。検索結果やカートの価格は注文額に使わない。
    form = Checkout(data=r.data)
    form.is_valid(raise_exception=True)
    items = snapshot(r.data["items"])
    fee = SHIPPING_FEES[form.validated_data["shipping_method"]]
    total = sum(i["line_total"] for i in items) + fee
    # 購入画面で確認した金額が届いた場合は、最新の単価と送料で再計算した合計に一致するか確かめる。
    if r.data.get("expected_total", total) != total:
        raise ValidationError("金額が変わりました。カートに戻り、最新の金額を確認してください。")
    with transaction.atomic():
        # 事前の検索を同時に通過することもある。購入者とキーの一意制約を使い、新規作成した側だけが Saga を開始する。
        order, created = Order.objects.get_or_create(
            owner=owner,
            key=key,
            defaults=dict(items=items, total=total, shipping_fee=fee, **form.validated_data),
        )
        if created:
            # 注文の新規作成と OrderCreated の登録を同じトランザクションで確定する。
            begin(order)
    return rows.values().get(pk=order.pk)


@route("GET DELETE")
def detail(r, pk):
    # 本人の注文に限定する。取消時は状態の確認から在庫への指示と注文更新まで行ロックを保ち、
    # 常駐処理が同じ注文の決済を並行して開始するのを防ぐ。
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
                "id state total shipping_fee shipping_method payment_method mode scenario owner created updated items",
                "-created id",
            ),
            "core_receipt": (Receipt, "id", "id"),
        },
    )


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("options", options),
    path("orders", orders),
    path("orders/<uuid:pk>", detail),
]
