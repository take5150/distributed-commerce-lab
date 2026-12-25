import time
from django.db import transaction
from django.urls import path
from shared.http import route, ValidationError
from shared.outbox import emit
from .models import Payment


@transaction.atomic
def charge(data):
    # HTTP とイベント購読の両方がここで模擬決済を行う。新規作成時だけ結果と通知を一緒に保存し、
    # 呼び出し元には初回か再試行かを区別できるよう created も返す。
    scenario = data["scenario"]
    method = data.get("payment_method", "card")
    if method not in ("card", "wallet") or scenario not in ("success", "failure", "timeout"):
        raise ValidationError()
    result = {"success": "PAID", "failure": "FAILED", "timeout": "TIMEOUT"}[scenario]
    # 注文IDを決済IDに使い、再試行では保存済みの結果を返す。
    row, created = Payment.objects.select_for_update().get_or_create(
        pk=data["id"],
        defaults={
            "amount": data["total"],
            "payment_method": method,
            "scenario": scenario,
            "state": result,
        },
    )
    if created:
        event_name = "PaymentSucceeded" if row.state == "PAID" else "PaymentFailed"
        emit(event_name, data)
    return row.state, created


@transaction.atomic
def void(pk):
    # 取消対象がない場合や取消済みの場合も完了と答える。行をロックし、実際に状態を変えたときだけ通知する。
    row = Payment.objects.select_for_update().filter(pk=pk).first()
    if not row or row.state == "VOID":
        return "VOID"
    row.state = "VOID"
    row.save()
    emit("PaymentCancelled", {"id": pk})
    return "VOID"


@route("POST DELETE", "internal")
def process(r):
    # Order が直接進行する方式の入口。POST は決済結果の取得を兼ね、DELETE は在庫を返す前の決済取消を担当する。
    if r.method == "DELETE":
        return {"state": void(r.data["id"])}
    state, created = charge(r.data)
    # 決済結果を保存した後で初回応答を遅らせ、Order の再試行を再現する。
    if state == "TIMEOUT" and created:
        time.sleep(4)
    return {"state": state}


@route("GET", "admin")
def payments(r):
    return list(Payment.objects.values()[:200])


@route("GET", "internal")
def db_status(r):
    from shared.observations import state_counts
    from shared.outbox import Outbox

    states = state_counts(Payment)
    return {
        "決済": sum(states.values()),
        "未送信イベント": Outbox.objects.filter(sent=None).count(),
        **states,
    }


@route("GET", "internal")
def db_rows(r, table):
    from shared.observations import model_page
    from shared.outbox import Receipt, outbox_page

    if table == "core_outbox":
        return outbox_page(r)
    return model_page(
        r,
        table,
        {
            "core_payment": (Payment, "id state amount payment_method scenario", "id"),
            "core_receipt": (Receipt, "id", "id"),
        },
    )


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("internal/pay", process),
    path("payments", payments),
]
