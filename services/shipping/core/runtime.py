from shared.events import subscribe, loop
from .store import save, flush


def handle(body):
    if body["event"] != "OrderConfirmed":
        return
    # 購入者と注文IDはイベントから受け取り、Shipping のストアに登録する。
    order = body["data"]
    save(order["id"], "REGISTERED", order["owner"])


def start():
    subscribe(handle)
    loop(flush, 0.8)
