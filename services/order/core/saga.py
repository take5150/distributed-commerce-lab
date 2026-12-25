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
    # 在庫や決済が注文 DB を参照せずに処理できるよう、確定済みの明細から商品別数量と請求額などを渡す。
    return {
        "id": str(order.id),
        "mode": order.mode,
        "total": order.total,
        "payment_method": order.payment_method,
        "shipping_method": order.shipping_method,
        "scenario": order.scenario,
        "items": {p["id"]: p["quantity"] for p in order.items},
        "owner": order.owner,
    }


def transition(order, state):
    # 途中の段階も保存して再開位置を残す。外部への通知が必要な状態だけ ORDER_EVENTS からイベント名を引く。
    order.state = state
    order.save()
    sagas.labels(state).inc()
    # 呼び出し元のトランザクションで、注文と次に送るイベントを一緒に保存する。
    event_name = ORDER_EVENTS.get(state)
    if event_name:
        emit(event_name, payload(order))


def begin(order):
    # HTTP の処理が終わってからも注文受付と後続の処理をたどれるよう、開始時のトレース情報を注文に残す。
    order.trace = carrier()
    transition(order, "CREATED")


def cancel(order):
    # 再度の取消にはそのまま成功を返す。決済開始後に在庫だけを戻すと請求が残り得るため、受付段階を制限する。
    if order.state == "CANCELLED":
        return
    if order.state not in ("CREATED", "HELD"):
        raise ValidationError("決済開始後は取消できません")
    # Choreography の引当は別ワーカーが進めるため、未引当のときだけ取消を許す。
    action = "abort" if order.mode == "choreography" else "release"
    # 在庫側で引当を防げたか、解放できたことを確認してから注文の取消を確定する。
    state = stock(order, action)
    if state not in ("REJECTED", "RELEASED"):
        raise ValidationError("既に処理中です")
    transition(order, "CANCELLED")


@transaction.atomic
def step(pk):
    # 取消などでロック中の注文は待たずに飛ばし、他の注文を先に進める。
    # 次の巡回で改めて状態を読み、保存済みの段階から1ステップだけ進める。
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
        # 決済成功だけでは配送を開始しない。引当確定の応答を得てから OrderConfirmed を保存する。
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
    # 1回の巡回で対象 ID を集め、注文ごとに別のトランザクションで step を実行する。
    # ある注文の通信が失敗しても次の注文を処理し、失敗した注文は次回、保存済みの段階からやり直す。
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
    # 通知を待つ間に取消や別の通知が先に進むことがある。注文行をロックして最新状態とイベントの両方で判断する。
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
