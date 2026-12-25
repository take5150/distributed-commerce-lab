from pymongo.database import Database
from typing import Any
from shared.trace import carrier
import os
import re
from pymongo import MongoClient, ReturnDocument
from rest_framework.exceptions import NotFound
from shared.http import new_id

db: Database[dict[str, Any]] = MongoClient(
    os.environ["MONGO_URL"], serverSelectionTimeoutMS=2000
).catalog
items = db.products
categories = db.categories


def init():
    items.create_index([("category", 1), ("price", 1)])
    items.create_index("id", unique=True)
    categories.create_index("name", unique=True)


def find(q="", category="", ids=""):
    # 論理削除済みの商品を除外する。注文側は返された ID と要求した ID を比較して取得できなかった商品を検出できる。
    query: dict[str, Any] = {"deleted": {"$ne": True}}
    if q:
        query["$or"] = [
            {field: {"$regex": re.escape(q), "$options": "i"}}
            for field in ("name", "brand", "description")
        ]
    if category:
        query["category"] = category
    if ids:
        query["id"] = {"$in": ids.split(",")}
    return list(items.find(query, {"_id": 0, "pending": 0, "trace": 0}).sort("name", 1).limit(200))


def get(pk):
    # 削除済みの原本も検索反映用に残るため、取得時に存在しない商品と同じ扱いにする。
    doc = items.find_one({"id": pk}, {"_id": 0, "pending": 0, "trace": 0})
    if not doc or doc.get("deleted"):
        raise NotFound()
    return doc


def save(data, pk=None):
    # 更新時は先に公開中の商品か確認する。新規登録だけ upsert を許し、存在しない ID への更新で商品を作らない。
    if pk:
        get(pk)
    if "category" in data:
        categories.update_one(
            {"name": data["category"]}, {"$setOnInsert": {"id": new_id()}}, upsert=True
        )
    # 検索へ送る未発行の印と版を商品本体と一緒に更新する。
    return items.find_one_and_update(
        {"id": pk or new_id()},
        {"$set": {**data, "pending": True, "trace": carrier()}, "$inc": {"version": 1}},
        upsert=not pk,
        return_document=ReturnDocument.AFTER,
        projection={"_id": 0, "pending": 0, "trace": 0},
    )
