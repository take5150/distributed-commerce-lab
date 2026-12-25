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
    # Orchestration の在庫更新は Order からの gRPC で行う。
    if data.get("mode") != "choreography":
        return
    reservation_state = change(ACTION_BY_EVENT[name], data["id"], data["items"])
    # 取消が引当に先行した場合も、操作後の状態 RELEASED に対応するイベントを返す。
    emit(EVENT_BY_RESERVATION_STATE[reservation_state], data)
