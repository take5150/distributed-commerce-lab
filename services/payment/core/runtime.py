import time
from shared.outbox import run
from .views import charge, void


def handle(name, data):
    if name != "StockHeld" or data["mode"] != "choreography":
        return
    if data["scenario"] == "timeout":
        time.sleep(2)
    state, _ = charge(data)
    # Choreography の失敗時は、受信処理の中で失敗イベントの保存に続けて決済を取り消す。
    if state != "PAID":
        void(data["id"])


def start():
    run(handle)
