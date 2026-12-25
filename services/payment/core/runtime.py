import time
from shared.outbox import run
from .views import charge, void


def handle(name, data):
    # イベントで決済を開始するのは引当成功時だけ。直接指示の方式では Order の HTTP 要求を待つ。
    if name != "StockHeld" or data["mode"] != "choreography":
        return
    if data["scenario"] == "timeout":
        # ここでは受信処理の遅れを再現する。処理が戻るまで SQS のメッセージは削除されない。
        time.sleep(2)
    state, _ = charge(data)
    # Choreography の失敗時は、受信処理の中で失敗イベントの保存に続けて決済を取り消す。
    if state != "PAID":
        void(data["id"])


def start():
    # StockHeld の受信と決済結果の発行を別々の常駐スレッドに任せる。
    run(handle)
