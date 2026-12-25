import time
import jwt
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth import authenticate
from django.db import IntegrityError
from django.shortcuts import get_object_or_404
from django.urls import path
from shared.http import route, ValidationError
from .models import Address


@route("POST", "public")
def account(r, action):
    name = r.data["username"].strip()
    password = r.data["password"]
    if action == "register":
        if not 1 <= len(name) <= 60 or len(password) < 8 or name.lower() == "labadmin":
            raise ValidationError("ユーザー名またはパスワードを確認してください")
        try:
            User.objects.create_user(name, password=password)
        except IntegrityError:
            raise ValidationError("登録済みです")
    user = authenticate(username=name, password=password)
    if not user:
        raise ValidationError("ログイン失敗")
    return {
        "token": jwt.encode(
            {"sub": str(user.id), "admin": user.is_staff, "exp": int(time.time()) + 14400},
            settings.SECRET_KEY,
            algorithm="HS256",
        ),
        "username": name,
        "admin": user.is_staff,
    }


@route("GET PATCH")
def me(r):
    user = get_object_or_404(User, pk=r.actor["sub"])
    if r.method == "PATCH":
        user.email = r.data["email"][:254]
        user.save(update_fields=["email"])
    return {"username": user.username, "email": user.email}


@route("GET POST PATCH DELETE")
def addresses(r, pk=None):
    rows = Address.objects.filter(owner_id=r.actor["sub"])
    if r.method == "GET":
        return (
            list(rows.values("id", "address"))
            if not pk
            else {"address": get_object_or_404(rows, id=pk).address}
        )
    if r.method == "DELETE" and pk:
        get_object_or_404(rows, id=pk).delete()
        return {}
    text = r.data["address"].strip()
    if not 1 <= len(text) <= 300:
        raise ValidationError("住所は1〜300文字です")
    row = get_object_or_404(rows, id=pk) if pk else Address(owner_id=r.actor["sub"])
    row.address = text
    row.save()
    return {"id": row.id, "address": text}


@route("GET", "internal")
def db_status(r):
    return {"ユーザー": User.objects.count(), "配送先": Address.objects.count()}


@route("GET", "internal")
def db_rows(r, table):
    from shared.observations import model_page

    return model_page(
        r,
        table,
        {
            "auth_user": (
                User,
                "id is_staff is_superuser is_active date_joined last_login",
                "-date_joined -id",
            ),
            "core_address": (Address, "id owner_id", "-id"),
        },
    )


routes = [path(action, account, {"action": action}) for action in ("login", "register")] + [
    path("internal/db-status", db_status),
    path("internal/db-rows/<slug:table>", db_rows),
    path("me", me),
    path("addresses", addresses),
    path("addresses/<int:pk>", addresses),
]
