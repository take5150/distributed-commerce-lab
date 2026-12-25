import time
from shared.outbox import run
from .views import charge, void


def handle(name, data):
    if name == "StockHeld" and data["mode"] == "choreography":
        if data["scenario"] == "timeout":
            time.sleep(2)
        state, _ = charge(data)
        if state != "PAID":
            void(data["id"])


def start():
    run(handle)
