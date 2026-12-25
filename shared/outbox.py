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
    # 業務更新と同じトランザクションで送信予定を残す。ロールバックした変更を外部に通知せず、
    # コミット直後に停止しても、再起動後に常駐スレッドの flush が未送信行を回収できる。
    Outbox.objects.create(body=event(name, data))


def flush():
    # 古い未送信行から最大50件を読み、1件の発行失敗で後続の通知まで止めないようにする。
    for row in Outbox.objects.filter(sent=None).order_by("id")[:50]:
        try:
            publish(row.body)
        except Exception:
            messages.labels("retry").inc()
            logging.exception("outbox %s", row.pk)
            continue
        # SNS 受付後に印を付ける。この間に停止すると同じ本文を再送するため、受信側も重複に備える。
        row.sent = timezone.now()
        row.save(update_fields=["sent"])


def run(handler):
    # 注文・在庫・決済で共通の起動処理。未送信行の発行と、受信したイベントの処理を独立して進める。
    @transaction.atomic
    def once(body):
        # 受信記録とハンドラーの更新は一緒に確定する。途中で失敗すれば再受信時にやり直せる。
        _, created = Receipt.objects.get_or_create(id=body["event_id"])
        if not created:
            # 前回のコミット後に SQS の削除だけが失敗した場合もここに来る。
            # 業務処理を重ねず正常終了し、consume に今回のメッセージを削除させる。
            messages.labels("duplicate").inc()
            return
        handler(body["event"], body["data"])

    loop(flush, 0.25)
    subscribe(once)
