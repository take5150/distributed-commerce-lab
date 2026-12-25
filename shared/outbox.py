import logging
from django.db import models, transaction
from django.db.models.fields.json import KeyTransform
from django.utils import timezone
from .events import event, publish, loop, subscribe
from .http import messages
from .observations import PAGE_SIZE, page_offset, table_page


class Outbox(models.Model):
    body = models.JSONField()
    sent = models.DateTimeField(null=True, db_index=True)

    class Meta:
        app_label = "core"


class Receipt(models.Model):
    id = models.CharField(primary_key=True, max_length=64)

    class Meta:
        app_label = "core"


def outbox_page(request):
    start = page_offset(request)
    columns = ["id", "sent", "event", "event_id", "event_version"]
    records = (
        Outbox.objects.order_by("-id")
        .annotate(
            event=KeyTransform("event", "body"),
            event_id=KeyTransform("event_id", "body"),
            event_version=KeyTransform("version", "body"),
        )
        .values(*columns)
    )
    return table_page(columns, records[start : start + PAGE_SIZE + 1])


def emit(name, data):
    # 発行元のDBに保存し、送信はコミット後に別ワーカーが行う。
    Outbox.objects.create(body=event(name, data))


def flush():
    for row in Outbox.objects.filter(sent=None).order_by("id")[:50]:
        try:
            publish(row.body)
        except Exception:
            messages.labels("retry").inc()
            logging.exception("outbox %s", row.pk)
            continue
        row.sent = timezone.now()
        row.save(update_fields=["sent"])


def run(handler):
    @transaction.atomic
    def once(body):
        # 受信記録とハンドラーの更新は一緒に確定する。途中で失敗すれば再受信時にやり直せる。
        _, created = Receipt.objects.get_or_create(id=body["event_id"])
        if not created:
            messages.labels("duplicate").inc()
            return
        handler(body["event"], body["data"])

    loop(flush, 0.25)
    subscribe(once)
