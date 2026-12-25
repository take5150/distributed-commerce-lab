from shared.outbox import emit
from .stock import change


def handle(name, data):
    if data.get("mode") != "choreography":
        return
    action = {"OrderCreated": "reserve", "PaymentSucceeded": "commit", "PaymentFailed": "release"}[
        name
    ]
    state = change(action, data["id"], data["items"])
    emit(
        {
            "HELD": "StockHeld",
            "REJECTED": "StockRejected",
            "COMMITTED": "StockCommitted",
            "RELEASED": "StockReleased",
        }[state],
        data,
    )
