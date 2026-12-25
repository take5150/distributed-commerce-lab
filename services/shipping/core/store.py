from typing import Any
from datetime import datetime, timezone
from boto3.dynamodb.types import TypeSerializer, TypeDeserializer
from rest_framework.exceptions import NotFound
from shared.events import aws, event, publish
from shared.http import ValidationError
import json

table = "shipments"


def encode(data):
    return {k: TypeSerializer().serialize(v) for k, v in data.items()}


def decode(data):
    return {k: TypeDeserializer().deserialize(v) for k, v in data.items()}


def get(pk):
    # 履歴の全件取得を避け、現在値の META だけを強い整合性で読む。更新直後の再送も最新状態で判断できる。
    record = (
        aws("dynamodb")
        .get_item(TableName=table, Key=encode({"id": pk, "sk": "META"}), ConsistentRead=True)
        .get("Item")
    )
    if record:
        return decode(record)
    return None


def save(pk, status, owner, shipping_method="standard"):
    # 配送の初回登録と管理者による更新を同じ経路で処理する。注文ごとに版を進め、
    # 同じ版の現在値・履歴・通知を対応付ける。条件付き書き込みで読み取り後の競合も検出する。
    old = get(pk)
    # 登録通知の再送で発送済みの配送を巻き戻さない。同じ状態の再指定も既存の行を返す。
    if old and status in ("REGISTERED", old["status"]):
        return old
    if not old and status != "REGISTERED":
        raise NotFound()
    if old and {"REGISTERED": "SHIPPED", "SHIPPED": "DELIVERED"}.get(old["status"]) != status:
        raise ValidationError("不正な配送遷移")
    version = int(old["version"]) + 1 if old else 1
    now = datetime.now(timezone.utc).isoformat()
    entry = {"id": pk, "status": status, "version": version, "at": now}
    current = {
        **entry,
        "sk": "META",
        "owner": owner,
        "shipping_method": old.get("shipping_method", "standard") if old else shipping_method,
    }
    if status == "SHIPPED":
        current["tracking_number"] = "LAB-" + pk.replace("-", "").upper()
    elif old and "tracking_number" in old:
        current["tracking_number"] = old["tracking_number"]
    history_entry = {**entry, "sk": f"H#{version:04}"}
    # 現在値の版を条件にして、同じ配送への並行更新を検出する。
    condition: dict[str, Any] = {"ConditionExpression": "attribute_not_exists(id)"}
    if old:
        condition = {
            "ConditionExpression": "#v = :prev",
            "ExpressionAttributeNames": {"#v": "version"},
            "ExpressionAttributeValues": encode({":prev": version - 1}),
        }
    event_name = {
        "REGISTERED": "ShippingRegistered",
        "SHIPPED": "ShippingStarted",
        "DELIVERED": "ShippingDelivered",
    }[status]
    pending = {"id": pk, "sk": f"OUT#{version}", "body": json.dumps(event(event_name, entry))}
    client = aws("dynamodb")
    try:
        # 現在値・履歴・未送信イベントを同じトランザクションで書き込む。
        client.transact_write_items(
            TransactItems=[
                {"Put": {"TableName": table, "Item": encode(current), **condition}},
                {"Put": {"TableName": table, "Item": encode(history_entry)}},
                {"Put": {"TableName": table, "Item": encode(pending)}},
            ]
        )
    except client.exceptions.TransactionCanceledException:
        raise ValidationError("配送情報の競合")
    return current


def flush():
    # 注文 ID をまたいで未送信の OUT# を探す。絞り込み後のページが空でも次のページに通知が残る場合があるため、
    # LastEvaluatedKey の有無で走査の終了を決める。
    client = aws("dynamodb")
    args = dict(
        TableName=table,
        FilterExpression="begins_with(sk,:prefix)",
        ExpressionAttributeValues=encode({":prefix": "OUT#"}),
    )
    while True:
        page = client.scan(**args)
        for row in page["Items"]:
            # 発行に失敗した場合は未送信行を残し、次の巡回で再試行する。
            publish(json.loads(row["body"]["S"]))
            client.delete_item(TableName=table, Key={k: row[k] for k in ("id", "sk")})
        if "LastEvaluatedKey" not in page:
            break
        args["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def history(pk):
    return [
        decode(i)
        for i in aws("dynamodb").query(
            TableName=table,
            KeyConditionExpression="id=:id AND begins_with(sk,:p)",
            ExpressionAttributeValues=encode({":id": pk, ":p": "H#"}),
            ConsistentRead=True,
        )["Items"]
    ]


def active() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    paginator = aws("dynamodb").get_paginator("scan")
    pages = paginator.paginate(
        TableName=table,
        ConsistentRead=True,
        FilterExpression="sk = :meta AND #status IN (:registered, :shipped)",
        ProjectionExpression="id, #status, #at, shipping_method, tracking_number",
        ExpressionAttributeNames={"#status": "status", "#at": "at"},
        ExpressionAttributeValues=encode(
            {":meta": "META", ":registered": "REGISTERED", ":shipped": "SHIPPED"}
        ),
    )
    for page in pages:
        rows.extend(decode(item) for item in page["Items"])
    return sorted(rows, key=lambda row: (row["status"], row["at"], row["id"]))


def many(owner, ids):
    client = aws("dynamodb")
    if not ids:
        rows = client.query(
            TableName=table,
            IndexName="by_owner",
            KeyConditionExpression="#o=:owner",
            ExpressionAttributeNames={"#o": "owner"},
            ExpressionAttributeValues=encode({":owner": owner}),
        )["Items"]
    else:
        args = {table: {"Keys": [encode({"id": pk, "sk": "META"}) for pk in set(ids[:100])]}}
        rows = []
        for _ in range(4):
            page = client.batch_get_item(RequestItems=args)
            rows += page["Responses"][table]
            args = page.get("UnprocessedKeys")
            if not args:
                break
        if args:
            raise RuntimeError("batch incomplete")
    return [decode(row) for row in rows if row["owner"]["S"] == owner]
