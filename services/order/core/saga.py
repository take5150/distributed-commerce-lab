import logging
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from shared.http import ValidationError, call, sagas
from shared.outbox import emit
from shared.trace import carrier, span
from .inventory import stock
from .models import Order


ORCHESTRATION_ACTIVE_STATES = ("CREATED", "HELD", "PAYING", "PAID", "VOIDING", "RELEASING")


def payload(order):
    return {
        "id": str(order.id),
        "mode": order.mode,
        "total": order.total,
        "scenario": order.scenario,
        "items": {p["id"]: p["quantity"] for p in order.items},
        "owner": order.owner,
    }


def transition(order, state):
    order.state = state
    order.save()
    sagas.labels(state).inc()
    if state in ("CONFIRMED", "CANCELLED", "CREATED"):
        emit("Order" + state.title(), payload(order))


def begin(order):
    order.trace = carrier()
    transition(order, "CREATED")


def cancel(order):
    if order.state == "CANCELLED":
        return
    if order.state not in ("CREATED", "HELD"):
        raise ValidationError("決済開始後は取消できません")
    state = stock(order, "abort" if order.mode == "choreography" else "release")
    if state not in ("REJECTED", "RELEASED"):
        raise ValidationError("既に処理中です")
    transition(order, "CANCELLED")


@transaction.atomic
def step(pk):
    order = Order.objects.select_for_update(skip_locked=True).filter(pk=pk).first()
    if not order:
        return
    with span("saga " + order.state, order.trace):
        if order.state == "CREATED":
            if timezone.now() - order.created < timedelta(seconds=2):
                return
            transition(order, "HELD" if stock(order, "reserve") == "HELD" else "CANCELLED")
        elif order.state == "HELD":
            transition(order, "PAYING")
        elif order.state == "PAYING":
            state = call("payment", "internal/pay", "POST", payload(order), timeout=1.5)["state"]
            transition(order, "PAID" if state == "PAID" else "VOIDING")
        elif order.state == "PAID":
            if stock(order, "commit") == "COMMITTED":
                transition(order, "CONFIRMED")
        elif order.state == "VOIDING":
            call("payment", "internal/pay", "DELETE", payload(order))
            transition(order, "RELEASING")
        elif order.state == "RELEASING":
            if stock(order, "release") == "RELEASED":
                transition(order, "CANCELLED")


def advance():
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
            from shared.http import messages

            messages.labels("retry").inc()
            logging.exception("retry order %s", pk)


def handle(name, data):
    row = Order.objects.select_for_update().get(pk=data["id"])
    if name.startswith("Shipping"):
        if row.state == "CONFIRMED" and name == "ShippingRegistered":
            transition(row, "COMPLETED")
        if row.state in ("CONFIRMED", "COMPLETED") and name == "ShippingStarted":
            transition(row, "SHIPPING")
    elif row.mode == "choreography" and row.state == "CREATED":
        if name == "StockCommitted":
            transition(row, "CONFIRMED")
        if name in ("StockRejected", "StockReleased"):
            transition(row, "CANCELLED")
