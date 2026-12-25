from django.http import Http404
from typing import cast
import os
import redis
from django.urls import path
from shared.http import route, ValidationError

db = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True, socket_timeout=3)
ttl = int(os.environ["CART_TTL"])
update = db.register_script("""
local n=tonumber(ARGV[2])
if ARGV[3]=='POST' then n=n+tonumber(redis.call('HGET',KEYS[1],ARGV[1]) or 0) end
if n<1 or n>999 then return 0 end
redis.call('HSET',KEYS[1],ARGV[1],n)
redis.call('EXPIRE',KEYS[1],ARGV[4])
return n
""")


def ping():
    return db.ping()


@route("GET POST PUT DELETE")
def cart(r):
    key = "cart:" + r.actor["sub"]
    if r.method == "DELETE":
        if r.data.get("id"):
            db.hdel(key, r.data["id"])
        else:
            db.delete(key)
    if r.method in ("POST", "PUT"):
        n = int(r.data["quantity"])
        if n < 1 or not update(keys=[key], args=[r.data["id"], n, r.method, ttl]):
            raise ValidationError("数量は1〜999です")
    return {
        "items": {k: int(v) for k, v in cast(dict, db.hgetall(key)).items()},
        "ttl": db.ttl(key),
    }


@route("GET", "internal")
def db_status(r):
    info = cast(dict, db.info("memory"))
    return {
        "キー総数": db.dbsize(),
        "使用メモリ (KiB)": info["used_memory"] // 1024,
        "設定 TTL (秒)": ttl,
    }


@route("GET", "internal")
def db_rows(r, table):
    from collections.abc import Iterator
    from shared.observations import page_offset, table_page, PAGE_SIZE

    if table != "carts":
        raise Http404
    start = page_offset(r)
    keys = sorted(set(cast(Iterator[str], db.scan_iter(match="cart:*"))))[
        start : start + PAGE_SIZE + 1
    ]
    pipe = db.pipeline(transaction=False)
    for key in keys:
        pipe.hgetall(key)
        pipe.ttl(key)
    results = pipe.execute()
    rows = (
        {"key": key, "ttl": ttl_left, "items": items}
        for key, items, ttl_left in zip(keys, results[::2], results[1::2])
    )
    return table_page(["key", "ttl", "items"], rows)


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("cart", cart),
]
