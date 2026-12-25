from shared.events import subscribe, loop
from .store import save, flush


def handle(body):
    if body["event"] == "OrderConfirmed":
        d = body["data"]
        save(d["id"], "REGISTERED", d["owner"])


def start():
    subscribe(handle)
    loop(flush, 0.8)
