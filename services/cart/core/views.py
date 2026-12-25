from django.http import Http404
from typing import cast
import json
import os
import redis
from django.urls import path
from shared.http import route, ValidationError

db = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True, socket_timeout=3)
ttl = int(os.environ["CART_TTL"])
update = db.register_script("""
local n=tonumber(ARGV[2])
local item=cjson.decode(redis.call('HGET',KEYS[1],ARGV[1]) or '0')
if type(item)=='number' then item={quantity=item} end
if ARGV[3]=='POST' then n=n+item.quantity end
if n<1 or n>999 then return 0 end
item.quantity=n
item.added_price=item.added_price or tonumber(ARGV[5] or '')
redis.call('HSET',KEYS[1],ARGV[1],cjson.encode(item))
redis.call('EXPIRE',KEYS[1],ARGV[4])
return n
""")


def unpack(items):
    # 旧形式は数量のみ。追加時の表示価格は比較専用で、注文額には使わない。
    quantities, prices = {}, {}
    for pk, raw in items.items():
        line = json.loads(raw)
        if isinstance(line, int):
            quantities[pk] = line
        else:
            quantities[pk] = line["quantity"]
            if "added_price" in line:
                prices[pk] = line["added_price"]
    return {"items": quantities, "added_prices": prices}


def ping():
    return db.ping()


@route("GET POST PUT DELETE")
def cart(r):
    # 検証済みの購入者 ID ごとに Redis のキーを分ける。注文受付後の全削除も本人のカートだけに適用する。
    key = "cart:" + r.actor["sub"]
    if r.method == "DELETE":
        if r.data.get("id"):
            db.hdel(key, r.data["id"])
        else:
            db.delete(key)
    if r.method in ("POST", "PUT"):
        n = int(r.data["quantity"])
        price = r.data.get("added_price", "")
        if price != "" and (type(price) is not int or not 1 <= price <= 100000000):
            raise ValidationError("追加時の価格が不正です")
        # 数量の読み取り・変更・期限更新を1本の Lua スクリプトで実行し、同時追加による上書きを防ぐ。
        # POST は既存の数量に加算し、PUT は指定数量に置き換える。
        if n < 1 or not update(keys=[key], args=[r.data["id"], n, r.method, ttl, price]):
            raise ValidationError("数量は1〜999です")
    return {
        **unpack(db.hgetall(key)),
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
        {"key": key, "ttl": ttl_left, **unpack(items)}
        for key, items, ttl_left in zip(keys, results[::2], results[1::2])
    )
    return table_page(["key", "ttl", "items", "added_prices"], rows)


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("cart", cart),
]
