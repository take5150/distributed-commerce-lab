from django.db import models, transaction
from django.utils import timezone
from .events import event, publish, loop, subscribe
from .http import messages


class Outbox(models.Model):
    body = models.JSONField()
    sent = models.DateTimeField(null=True, db_index=True)

    class Meta:
        app_label = "core"


class Receipt(models.Model):
    id = models.CharField(primary_key=True, max_length=64)

    class Meta:
        app_label = "core"


def emit(name, data):
    Outbox.objects.create(body=event(name, data))


def flush():
    for row in Outbox.objects.filter(sent=None).order_by("id")[:50]:
        try:
            publish(row.body)
        except Exception:
            messages.labels("retry").inc()
            __import__("logging").exception("outbox %s", row.pk)
            continue
        row.sent = timezone.now()
        row.save(update_fields=["sent"])


def run(handler):
    @transaction.atomic
    def once(body):
        if Receipt.objects.get_or_create(id=body["event_id"])[1]:
            handler(body["event"], body["data"])
        else:
            messages.labels("duplicate").inc()

    loop(flush, 0.25)
    subscribe(once)
