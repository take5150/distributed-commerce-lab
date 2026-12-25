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
    return dict(event=name, data=data, event_id=new_id(), version=1, trace=carrier())


def publish(body):
    schema.validate(body)
    with span("publish " + body["event"], body["trace"]):
        aws("sns").publish(
            TopicArn="arn:aws:sns:us-east-1:000000000000:commerce",
            Message=json.dumps(body, ensure_ascii=False),
            MessageAttributes={"event": {"DataType": "String", "StringValue": body["event"]}},
        )
        messages.labels("sent").inc()


def loop(fn, delay=0.4):
    def run():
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
    path = urlparse(aws("sqs").get_queue_url(QueueName=name)["QueueUrl"]).path
    return os.environ["BUS_URL"] + path


def subscribe(handler):
    service = settings.SERVICE
    sqs = aws("sqs")

    def consume():
        url = queue(service)
        for row in sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=1).get(
            "Messages", []
        ):
            try:
                body = json.loads(row["Body"])
                schema.validate(body)
                with span("consume " + body["event"], body["trace"]):
                    handler(body)
                # 受信処理が完了してから削除する。例外時は可視性タイムアウト後に再受信できる。
                sqs.delete_message(QueueUrl=url, ReceiptHandle=row["ReceiptHandle"])
                messages.labels("processed").inc()
            except Exception:
                log.exception("message %s", row["MessageId"])
                messages.labels("retry").inc()

    def dead_letters():
        n = sqs.get_queue_attributes(
            QueueUrl=queue(service + "-dlq"), AttributeNames=["ApproximateNumberOfMessages"]
        )
        dlq.set(int(n["Attributes"]["ApproximateNumberOfMessages"]))

    loop(consume, 0.05)
    loop(dead_letters, 10)
