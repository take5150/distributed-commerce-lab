from shared.outbox import emit
from .stock import change


ACTION_BY_EVENT = {
    "OrderCreated": "reserve",
    "PaymentSucceeded": "commit",
    "PaymentFailed": "release",
}
EVENT_BY_RESERVATION_STATE = {
    "HELD": "StockHeld",
    "REJECTED": "StockRejected",
    "COMMITTED": "StockCommitted",
    "RELEASED": "StockReleased",
}


def handle(name, data):
    # Orchestration では Order が直接指示するため、同じ通知でも受信記録の保存だけで終える。
    # Choreography では通知名を在庫操作に変換し、実際の引当結果を次のサービスに伝える。
    if data.get("mode") != "choreography":
        return
    reservation_state = change(ACTION_BY_EVENT[name], data["id"], data["items"])
    # 取消が引当に先行した場合も、操作後の状態 RELEASED に対応するイベントを返す。
    emit(EVENT_BY_RESERVATION_STATE[reservation_state], data)
