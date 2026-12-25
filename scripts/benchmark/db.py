"""一時的な比較用データベース群のみを使う。"""

import json
import os
import uuid
import time
import statistics
import boto3
import pymongo
import psycopg
import redis
import requests

n = int(os.getenv("ROWS", "1000"))
rounds = int(os.getenv("ROUNDS", "30"))
tag = "b" + uuid.uuid4().hex
pg = psycopg.connect(
    host="user-pg", dbname="user", user="lab", password=os.environ["DB_PASSWORD"], autocommit=True
)
mongo = pymongo.MongoClient(os.environ["MONGO_URL"]).bench[tag]
cache = redis.Redis.from_url(os.environ["REDIS_URL"])
dynamo = boto3.client(
    "dynamodb",
    endpoint_url="http://dynamo:4566",
    region_name="us-east-1",
    aws_access_key_id="test",
    aws_secret_access_key="test",
)
web = requests.Session()
index = "http://opensearch:9200/" + tag
pg.execute("create temp table category(id int primary key,category text)")
pg.execute("insert into category values(1,'pc')")
pg.execute(
    "create temp table product(id int primary key, name text, cid int references category(id))"
)
rows = [dict(id=i, name=f"computer model{i}", category="pc") for i in range(n)]
with pg.cursor().copy("copy product from stdin") as copy:
    for row in rows:
        copy.write_row((row["id"], row["name"], 1))
mongo.insert_many([dict(row) for row in rows])
cache.mset({str(r["id"]): r["name"] for r in rows})
for offset in range(0, n, 25):
    batch = [
        {
            "PutRequest": {
                "Item": {
                    "id": {"S": tag + str(i // 10)},
                    "sk": {"S": str(i)},
                    "name": {"S": rows[i]["name"]},
                }
            }
        }
        for i in range(offset, min(n, offset + 25))
    ]
    assert not dynamo.batch_write_item(RequestItems={"shipments": batch})["UnprocessedItems"]
web.put(
    index, json={"settings": {"number_of_shards": 1, "number_of_replicas": 0}}
).raise_for_status()
content = "".join('{"index":{}}\n' + json.dumps(row) + "\n" for row in rows)
result = web.post(
    index + "/_bulk?refresh=true", data=content, headers={"Content-Type": "application/x-ndjson"}
).json()
assert not result["errors"]


def measure(label, fn):
    samples = []
    for i in range(rounds + 3):
        start = time.perf_counter()
        result = fn()
        elapsed = (time.perf_counter() - start) * 1000
        assert result is not None
        if i >= 3:
            samples.append(elapsed)
    print(
        json.dumps(
            dict(
                test=label,
                rows=n,
                runs=rounds,
                median_ms=statistics.median(samples),
                p95_ms=sorted(samples)[int(0.95 * (rounds - 1))],
            )
        )
    )


pk = n // 2
name = rows[pk]["name"]


def by_name():
    return pg.execute("select id from product where name=%s", (name,)).fetchone()


def by_doc():
    return mongo.find_one({"name": name}, {"_id": 0, "id": 1})


pg.execute("analyze product")
measure("pg_seq", by_name)
measure("mongo_seq", by_doc)
pg.execute("create index on product(name)")
mongo.create_index("name")
measure("pg_index", by_name)
measure("mongo_index", by_doc)
mongo.create_index("id")
measure(
    "pg_join",
    lambda: pg.execute(
        "select p.id,p.name,c.category from product p join category c on p.cid=c.id where p.id=%s",
        (pk,),
    ).fetchone(),
)
measure("mongo_embed", lambda: mongo.find_one({"_id": {"$exists": True}, "id": pk}, {"_id": 0}))
measure("pg_key", lambda: pg.execute("select name from product where id=%s", (pk,)).fetchone()[0])
measure("redis_key", lambda: cache.get(str(pk)).decode())


def read(query):
    args = {
        "TableName": "shipments",
        "ExpressionAttributeValues": {":id": {"S": tag + str(pk // 10)}},
    }
    args["KeyConditionExpression" if query else "FilterExpression"] = "id=:id"
    rows = []
    while True:
        page = (dynamo.query if query else dynamo.scan)(**args)
        rows.extend(page["Items"])
        if not page.get("LastEvaluatedKey"):
            break
        args["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return rows


assert len(read(True)) == len(read(False))
measure("dynamo_query", lambda: read(True))
measure("dynamo_scan", lambda: read(False))
pg.execute("create index on product using gin(to_tsvector('simple',name))")
term = "model" + str(pk)
measure(
    "pg_fulltext",
    lambda: pg.execute(
        "select id from product where to_tsvector('simple',name) @@ plainto_tsquery('simple',%s)",
        (term,),
    ).fetchone()[0],
)
measure(
    "opensearch_fulltext",
    lambda: web.post(
        index + "/_search", json={"query": {"match": {"name": term}}, "_source": ["id"]}
    ).json()["hits"]["hits"][0]["_source"]["id"],
)
