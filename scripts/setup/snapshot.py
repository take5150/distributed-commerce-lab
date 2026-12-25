"""ローカル専用。起動中の各所有サービスからのみ実行する。"""

import os
import json
import base64
import sys
import django

django.setup()
from shared.events import aws  # noqa: E402

service = os.environ["SERVICE"]


def export():
    if service == "product":
        s3 = aws("s3")
        result = []
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket="lab-products"):
            for entry in page.get("Contents", []):
                obj = s3.get_object(Bucket="lab-products", Key=entry["Key"])
                result.append(
                    [
                        entry["Key"],
                        obj["ContentType"],
                        base64.b64encode(obj["Body"].read()).decode(),
                    ]
                )
        return result
    if service == "shipping":
        return [
            row
            for page in aws("dynamodb").get_paginator("scan").paginate(TableName="shipments")
            for row in page["Items"]
        ]
    raise ValueError(service)


def restore(rows):
    if service == "product":
        s3 = aws("s3")
        for key, mime, content in rows:
            s3.put_object(
                Bucket="lab-products", Key=key, Body=base64.b64decode(content), ContentType=mime
            )
    elif service == "shipping":
        db = aws("dynamodb")
        for row in rows:
            try:
                db.put_item(
                    TableName="shipments", Item=row, ConditionExpression="attribute_not_exists(id)"
                )
            except db.exceptions.ConditionalCheckFailedException:
                pass
    else:
        raise ValueError(service)


if sys.argv[1] == "export":
    print(json.dumps(export()))
else:
    restore(json.load(sys.stdin))
