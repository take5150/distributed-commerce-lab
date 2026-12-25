"""テスト固有IDの不正メッセージだけを回収する。Searchコンテナから実行。"""

import django
import json
import time
import uuid
import requests

django.setup()
from shared.events import aws, queue, event, publish  # noqa: E402

sqs = aws("sqs")
marker = str(uuid.uuid4())
bad = json.dumps({"poison": marker})
sqs.send_message(QueueUrl=queue("search"), MessageBody=bad)
doc = dict(id=marker, name="fixture" + marker, category="test", price=400, attributes={}, version=2)
body = event("ProductUpdated", doc)
publish(body)
publish(body)
publish(event("ProductUpdated", {**doc, "price": 200, "version": 1}))
time.sleep(4)
res = requests.get("http://search:8000/search", params={"q": doc["name"]}).json()
assert len(res) == 1 and res[0]["price"] == 400, res
publish(event("ProductUpdated", {**doc, "version": 3, "deleted": True}))
publish(body)
time.sleep(4)
assert not requests.get("http://search:8000/search", params={"q": doc["name"]}).json()
print("PASS duplicate, stale event and deletion", flush=True)
dlq = queue("search-dlq")
for _ in range(45):
    for message in sqs.receive_message(
        QueueUrl=dlq, WaitTimeSeconds=2, VisibilityTimeout=1, MaxNumberOfMessages=10
    ).get("Messages", []):
        if message["Body"] == bad:
            print("PASS DLQ", flush=True)
            sqs.delete_message(QueueUrl=dlq, ReceiptHandle=message["ReceiptHandle"])
            raise SystemExit(0)
    time.sleep(0.2)
raise AssertionError("DLQ deadline")
