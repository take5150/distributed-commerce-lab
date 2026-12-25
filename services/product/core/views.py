from django.http import Http404
from .images import upload, download
from django.urls import path
from rest_framework import serializers
from shared.http import route, new_id, ValidationError
from . import repository as repo


def ping():
    repo.db.command("ping")


class Product(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    brand = serializers.CharField(max_length=80, allow_blank=True, default="")
    description = serializers.CharField(max_length=1000, allow_blank=True, default="")
    category = serializers.CharField(max_length=80)
    price = serializers.IntegerField(min_value=1, max_value=100000000)
    attributes = serializers.DictField(child=serializers.CharField(max_length=200), default=dict)

    def validate_attributes(self, value):
        if any("." in k or "$" in k or not k for k in value):
            raise ValidationError("属性名が不正です")
        return value


@route("GET POST", "write")
def products(r):
    # 注文時は ids で指定した複数商品の原本を一度に返す。明細ごとの HTTP 往復を避ける。
    if r.method == "GET":
        return repo.find(*(r.GET.get(k, "") for k in ("q", "category", "ids")))
    form = Product(data=r.data)
    form.is_valid(raise_exception=True)
    return repo.save(form.validated_data)


@route("GET PATCH DELETE", "write")
def detail(r, pk):
    # 価格だけの変更も受け付けるため、PATCH は渡された項目だけを検証する。
    # 削除も版を持つ更新として保存し、検索側に削除を伝えられるようにする。
    if r.method == "GET":
        return repo.get(pk)
    if r.method == "DELETE":
        return repo.save({"deleted": True}, pk)
    form = Product(data=r.data, partial=True)
    form.is_valid(raise_exception=True)
    return repo.save(form.validated_data, pk)


@route("GET POST DELETE", "write")
def categories(r):
    if r.method == "GET":
        return list(repo.categories.find({}, {"_id": 0}))
    name = r.data["name"].strip()
    if not name:
        raise ValidationError()
    if r.method == "DELETE":
        if repo.items.count_documents({"category": name, "deleted": {"$ne": True}}):
            raise ValidationError("使用中です")
        repo.categories.delete_one({"name": name})
    else:
        repo.categories.update_one({"name": name}, {"$setOnInsert": {"id": new_id()}}, upsert=True)
    return {"name": name}


@route("GET", "internal")
def db_status(r):
    return {
        "公開商品": repo.items.count_documents({"deleted": {"$ne": True}}),
        "削除済み": repo.items.count_documents({"deleted": True}),
        "カテゴリ": repo.categories.count_documents({}),
    }


@route("GET", "internal")
def image_status(r):
    from shared.events import aws
    from .images import bucket

    pages = aws("s3").get_paginator("list_objects_v2").paginate(Bucket=bucket)
    count = size = 0
    for page in pages:
        for obj in page.get("Contents", []):
            count += 1
            size += obj["Size"]
    return {"画像": count, "合計 (バイト)": size}


@route("GET", "internal")
def db_rows(r, table):
    from itertools import islice
    from bson import ObjectId
    from shared.events import aws
    from shared.observations import PAGE_SIZE, page_offset, table_page
    from .images import bucket

    start = page_offset(r)
    if table == "objects":
        pages = aws("s3").get_paginator("list_objects_v2").paginate(Bucket=bucket)
        objects = sorted(
            (obj for page in pages for obj in page.get("Contents", [])),
            key=lambda obj: (obj["LastModified"], obj["Key"]),
            reverse=True,
        )
        return table_page(
            ["Key", "Size", "LastModified", "ETag", "StorageClass"],
            islice(objects, start, None),
        )
    if table == "products":
        collection = repo.items
        columns = "_id id name brand category price description version deleted pending attributes image".split()
    elif table == "categories":
        collection = repo.categories
        columns = ["_id", "id", "name"]
    else:
        raise Http404
    records = collection.find({}, dict.fromkeys(columns, 1)).sort("_id", -1)

    def row(doc):
        key = doc["_id"]
        return {
            **doc,
            "_id": str(key),
            "created": key.generation_time if isinstance(key, ObjectId) else None,
        }

    return table_page(
        ["created", *columns],
        (row(doc) for doc in records.skip(start).limit(PAGE_SIZE + 1)),
    )


routes = [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("internal/image-status", image_status),
    path("products", products),
    path("products/<str:pk>", detail),
    path("categories", categories),
]
routes += [path("products/<str:pk>/image", upload), path("images/<uuid:key>", download)]
