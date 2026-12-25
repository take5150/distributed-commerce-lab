#!/bin/sh
set -eu
docker compose exec -T order python manage.py shell -c '
from shared.outbox import Outbox
from core.models import Order
import time
o=Order.objects.filter(state__in=["COMPLETED","SHIPPING"]).last()
assert o,"成功注文が必要です"
r=Outbox.objects.get(body__event="OrderConfirmed",body__data__id=str(o.id))
r.sent=None
r.save()
for _ in range(50):
    r.refresh_from_db()
    if r.sent:break
    time.sleep(.2)
assert r.sent
print("再送",r.body["event_id"])
'
docker compose exec -T shipping python manage.py shell -c '
from core.store import history,aws,table
items=aws("dynamodb").scan(TableName=table)["Items"]
assert items
for pk in {i["id"]["S"] for i in items}:
    assert sum(i["status"]=="REGISTERED" for i in history(pk))==1
print("配送登録の重複なし")
'
