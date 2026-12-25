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
    record = (
        aws("dynamodb")
        .get_item(TableName=table, Key=encode({"id": pk, "sk": "META"}), ConsistentRead=True)
        .get("Item")
    )
    if record:
        return decode(record)
    return None


def save(pk, status, owner):
    old = get(pk)
    if old and status == "REGISTERED":
        return old
    if old and old["status"] == status:
        return old
    if not old and status != "REGISTERED":
        raise NotFound()
    if old and {"REGISTERED": "SHIPPED", "SHIPPED": "DELIVERED"}.get(old["status"]) != status:
        raise ValidationError("不正な配送遷移")
    version = int(old["version"]) + 1 if old else 1
    now = datetime.now(timezone.utc).isoformat()
    entry = {"id": pk, "status": status, "version": version, "at": now}
    row = {**entry, "sk": "META", "owner": owner}
    condition: dict[str, Any] = (
        {"ConditionExpression": "attribute_not_exists(id)"}
        if not old
        else {
            "ConditionExpression": "#v = :prev",
            "ExpressionAttributeNames": {"#v": "version"},
            "ExpressionAttributeValues": encode({":prev": version - 1}),
        }
    )
    name = {
        "REGISTERED": "ShippingRegistered",
        "SHIPPED": "ShippingStarted",
        "DELIVERED": "ShippingDelivered",
    }[status]
    pending = {"id": pk, "sk": "OUT#" + str(version), "body": json.dumps(event(name, entry))}
    client = aws("dynamodb")
    try:
        client.transact_write_items(
            TransactItems=[
                {"Put": {"TableName": table, "Item": encode(item), **cond}}
                for item, cond in [
                    (row, condition),
                    ({**entry, "sk": f"H#{version:04}"}, {}),
                    (pending, {}),
                ]
            ]
        )
    except client.exceptions.TransactionCanceledException:
        raise ValidationError("配送情報の競合")
    return row


def flush():
    client = aws("dynamodb")
    args = dict(
        TableName=table,
        FilterExpression="begins_with(sk,:prefix)",
        ExpressionAttributeValues=encode({":prefix": "OUT#"}),
    )
    while True:
        page = client.scan(**args)
        for row in page["Items"]:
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
        ProjectionExpression="id, #status, #at",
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
