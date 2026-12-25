from .images import upload, download
from django.urls import path
from rest_framework import serializers
from shared.http import route, new_id, ValidationError
from . import repository as repo


def ping():
    repo.db.command("ping")


class Product(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    category = serializers.CharField(max_length=80)
    price = serializers.IntegerField(min_value=1, max_value=100000000)
    attributes = serializers.DictField(child=serializers.CharField(max_length=200), default=dict)

    def validate_attributes(self, value):
        if any("." in k or "$" in k or not k for k in value):
            raise ValidationError("属性名が不正です")
        return value


@route("GET POST", "write")
def products(r):
    if r.method == "GET":
        return repo.find(*(r.GET.get(k, "") for k in ("q", "category", "ids")))
    form = Product(data=r.data)
    form.is_valid(raise_exception=True)
    return repo.save(form.validated_data)


@route("GET PATCH DELETE", "write")
def detail(r, pk):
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


routes = [
    path("products", products),
    path("products/<str:pk>", detail),
    path("categories", categories),
]
routes += [path("products/<str:pk>/image", upload), path("images/<uuid:key>", download)]
