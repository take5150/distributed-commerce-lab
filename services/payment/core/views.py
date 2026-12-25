import time
from django.db import transaction
from django.urls import path
from shared.http import route, ValidationError
from shared.outbox import emit
from .models import Payment


@transaction.atomic
def charge(data):
    scenario = data["scenario"]
    if scenario not in ("success", "failure", "timeout"):
        raise ValidationError()
    row, created = Payment.objects.select_for_update().get_or_create(
        pk=data["id"],
        defaults={
            "amount": data["total"],
            "scenario": scenario,
            "state": {"success": "PAID", "failure": "FAILED", "timeout": "TIMEOUT"}[scenario],
        },
    )
    if created:
        emit("PaymentSucceeded" if row.state == "PAID" else "PaymentFailed", data)
    return row.state, created


@transaction.atomic
def void(pk):
    row = Payment.objects.select_for_update().filter(pk=pk).first()
    if row and row.state != "VOID":
        row.state = "VOID"
        row.save()
        emit("PaymentCancelled", {"id": pk})
    return "VOID"


@route("POST DELETE", "internal")
def process(r):
    if r.method == "DELETE":
        return {"state": void(r.data["id"])}
    state, created = charge(r.data)
    if state == "TIMEOUT" and created:
        time.sleep(4)
    return {"state": state}


@route("GET", "admin")
def payments(r):
    return list(Payment.objects.values()[:200])


routes = [path("internal/pay", process), path("payments", payments)]
