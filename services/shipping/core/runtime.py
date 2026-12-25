from shared.events import subscribe, loop
from .store import save, flush


def handle(body):
    # 注文確定後に配送を登録する。登録後に SQS の削除だけが失敗しても、同じ注文 ID で save を再実行できる。
    if body["event"] != "OrderConfirmed":
        return
    order = body["data"]
    save(order["id"], "REGISTERED", order["owner"], order.get("shipping_method", "standard"))


def start():
    # 注文確定の受信と配送通知の発行を分ける。管理画面の更新で作った通知も同じ flush が回収する。
    subscribe(handle)
    loop(flush, 0.8)
