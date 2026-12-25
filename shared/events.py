import json
import logging
import os
import threading
import time
from functools import cache
from urllib.parse import urlparse
import boto3
from botocore.config import Config
from django.db import close_old_connections
from django.conf import settings
from jsonschema import Draft202012Validator
from .http import new_id, messages, dlq
from .trace import carrier, span

schema = Draft202012Validator(json.loads((settings.ROOT / "contracts/events/v1.json").read_text()))
log = logging.getLogger("events")


@cache
def aws(service):
    key, host = {"s3": ("S3_URL", "objects"), "dynamodb": ("DYNAMO_URL", "dynamo")}.get(
        service, ("BUS_URL", "bus")
    )
    url = os.environ[key]
    if url != f"http://{host}:4566":
        raise ValueError("LocalStack限定")
    return boto3.client(
        service,
        endpoint_url=url,
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 1}),
    )


def event(name, data):
    # 発行前にイベントの識別子とトレース情報を本文に含める。保存済みの本文を再送するときも同じ ID を使える。
    return dict(event=name, data=data, event_id=new_id(), version=1, trace=carrier())


def publish(body):
    # SNS は本文の中身ではなく、購読設定と照合するための event 属性で配信先を選ぶ。
    # 発行成功は SNS が受け付けた段階を示す。購読先の処理完了は待たない。
    schema.validate(body)
    with span("publish " + body["event"], body["trace"]):
        aws("sns").publish(
            TopicArn="arn:aws:sns:us-east-1:000000000000:commerce",
            Message=json.dumps(body, ensure_ascii=False),
            MessageAttributes={"event": {"DataType": "String", "StringValue": body["event"]}},
        )
        messages.labels("sent").inc()


def loop(fn, delay=0.4):
    # 処理ごとに専用スレッドを作る。例えば SQS の応答待ち中も、別のスレッドで発行できる。
    # 同じスレッドでは前の処理が終わってから delay 秒待つため、処理時間が長くても重ならない。
    def run():
        # 常駐スレッドには HTTP リクエストの開始・終了がないため、周回ごとに古い DB 接続を整理する。
        while True:
            close_old_connections()
            try:
                fn()
            except Exception:
                log.exception("retry %s", fn.__name__)
                messages.labels("retry").inc()
                time.sleep(1)
            finally:
                close_old_connections()
            time.sleep(delay)

    threading.Thread(target=run, name=fn.__name__, daemon=True).start()


@cache
def queue(name):
    # LocalStack が返した URL のキュー識別部分を使い、コンテナから到達できる接続先にそろえる。
    path = urlparse(aws("sqs").get_queue_url(QueueName=name)["QueueUrl"]).path
    return os.environ["BUS_URL"] + path


def subscribe(handler):
    # サービス名と同名のキューを読む。起動時に渡された handler が、受信したイベントの処理を決める。
    service = settings.SERVICE
    sqs = aws("sqs")

    def consume():
        # 受信側から SQS に問い合わせ、空なら最大1秒待つ。返った最大10件は1件ずつ処理する。
        # 空のときもこの関数は終了し、外側の loop が50ミリ秒待って再び呼び出す。
        url = queue(service)
        for row in sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=1).get(
            "Messages", []
        ):
            try:
                # SNS の RawMessageDelivery が有効なので、本文を直接復元できる。
                # 業務処理に渡す前に形式を検証し、不正な1件が同じバッチの後続処理を妨げないようにする。
                body = json.loads(row["Body"])
                schema.validate(body)
                with span("consume " + body["event"], body["trace"]):
                    handler(body)
                # 受信処理が完了してから削除する。例外時は可視性タイムアウト後に再受信できる。
                sqs.delete_message(QueueUrl=url, ReceiptHandle=row["ReceiptHandle"])
                messages.labels("processed").inc()
            except Exception:
                # ここでは削除も再投入もしない。受信から8秒後に再び見えるようになり、
                # 受信回数の上限を超えたメッセージは SQS が DLQ に移す（ready.sh の設定）。
                log.exception("message %s", row["MessageId"])
                messages.labels("retry").inc()

    def dead_letters():
        # 処理できなかった件数を監視する。属性の取得だけなら DLQ のメッセージは調査用に残る。
        n = sqs.get_queue_attributes(
            QueueUrl=queue(service + "-dlq"), AttributeNames=["ApproximateNumberOfMessages"]
        )
        dlq.set(int(n["Attributes"]["ApproximateNumberOfMessages"]))

    loop(consume, 0.05)
    loop(dead_letters, 10)
