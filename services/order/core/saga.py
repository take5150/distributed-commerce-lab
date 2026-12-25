import logging
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from shared.http import ValidationError, call, messages, sagas
from shared.outbox import emit
from shared.trace import carrier, span
from .inventory import stock
from .models import Order


ORCHESTRATION_ACTIVE_STATES = ("CREATED", "HELD", "PAYING", "PAID", "VOIDING", "RELEASING")
ORDER_EVENTS = {
    "CREATED": "OrderCreated",
    "CONFIRMED": "OrderConfirmed",
    "CANCELLED": "OrderCancelled",
}


def payload(order):
    return {
        "id": str(order.id),
        "mode": order.mode,
        "total": order.total,
        "scenario": order.scenario,
        "items": {p["id"]: p["quantity"] for p in order.items},
        "owner": order.owner,
    }


def transition(order, state):
    order.state = state
    order.save()
    sagas.labels(state).inc()
    # 呼び出し元のトランザクションで、注文と次に送るイベントを一緒に保存する。
    event_name = ORDER_EVENTS.get(state)
    if event_name:
        emit(event_name, payload(order))


def begin(order):
    order.trace = carrier()
    transition(order, "CREATED")


def cancel(order):
    if order.state == "CANCELLED":
        return
    if order.state not in ("CREATED", "HELD"):
        raise ValidationError("決済開始後は取消できません")
    # Choreography の引当は別ワーカーが進めるため、未引当のときだけ取消を許す。
    action = "abort" if order.mode == "choreography" else "release"
    state = stock(order, action)
    if state not in ("REJECTED", "RELEASED"):
        raise ValidationError("既に処理中です")
    transition(order, "CANCELLED")


@transaction.atomic
def step(pk):
    # 取消や別ワーカーとの競合を避け、永続化済みの段階から1ステップ進める。
    order = Order.objects.select_for_update(skip_locked=True).filter(pk=pk).first()
    if not order:
        return
    with span("saga " + order.state, order.trace):
        if order.state == "CREATED":
            # 学習用の取消操作を試せるよう、受付直後の引当を待つ。
            if timezone.now() - order.created < timedelta(seconds=2):
                return
            state = stock(order, "reserve")
            transition(order, "HELD" if state == "HELD" else "CANCELLED")
        elif order.state == "HELD":
            transition(order, "PAYING")
        elif order.state == "PAYING":
            # 応答が途切れると PAYING のまま残り、次回も同じ注文IDで決済を問い合わせる。
            state = call("payment", "internal/pay", "POST", payload(order), timeout=1.5)["state"]
            transition(order, "PAID" if state == "PAID" else "VOIDING")
        elif order.state == "PAID":
            if stock(order, "commit") == "COMMITTED":
                transition(order, "CONFIRMED")
        elif order.state == "VOIDING":
            # 決済取消の応答を受けてから、在庫を返す段階に進む。
            call("payment", "internal/pay", "DELETE", payload(order))
            transition(order, "RELEASING")
        elif order.state == "RELEASING":
            if stock(order, "release") == "RELEASED":
                transition(order, "CANCELLED")


def advance():
    ids = (
        Order.objects.filter(
            mode="orchestration",
            state__in=ORCHESTRATION_ACTIVE_STATES,
        )
        .order_by("updated")
        .values_list("id", flat=True)
    )
    for pk in list(ids):
        try:
            step(pk)
        except Exception:
            messages.labels("retry").inc()
            logging.exception("retry order %s", pk)


def handle(name, data):
    order = Order.objects.select_for_update().get(pk=data["id"])

    # 両方式で配送通知を受ける。発送が先に届いても、後続の登録通知で状態を戻さない。
    if name == "ShippingRegistered" and order.state == "CONFIRMED":
        transition(order, "COMPLETED")
    elif name == "ShippingStarted" and order.state in ("CONFIRMED", "COMPLETED"):
        transition(order, "SHIPPING")

    # Choreography では在庫側から結果が届くまで、注文は CREATED で待つ。
    if order.mode != "choreography" or order.state != "CREATED":
        return
    if name == "StockCommitted":
        transition(order, "CONFIRMED")
    elif name in ("StockRejected", "StockReleased"):
        transition(order, "CANCELLED")
