import os
import time
import logging
import uuid
from functools import wraps
import jwt
import requests
from django.http import HttpResponse, JsonResponse
from django.urls import path
from django.conf import settings
from django.db import connection
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError, PermissionDenied, APIException
from rest_framework.response import Response
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

latency = Histogram("lab_http_seconds", "HTTP duration", ["method", "status"])
db = Gauge("lab_db_ready", "DB connectivity")
messages = Counter("lab_messages", "Queue processing", ["result"])
dlq = Gauge("lab_dlq", "Dead letters")
sagas = Counter("lab_saga", "Saga transitions", ["state"])
logger = logging.getLogger("lab")
KEY = os.environ["SERVICE_KEY"]


class Unavailable(APIException):
    status_code = 503
    default_detail = "依存サービスに接続できません"


def identity(request):
    # 利用者 ID と有効期限を必須にする。検証を通った sub を各サービスが所有者の絞り込みに使う。
    token = request.headers.get("Authorization", "")
    if not token.startswith("Bearer "):
        raise PermissionDenied("ログインしてください")
    try:
        return jwt.decode(
            token[7:],
            settings.SECRET_KEY,
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError:
        raise PermissionDenied("トークンが無効です")


def route(methods, access="user"):
    # 各 API の入口で呼び出し元を確認する。内部通信にはサービスキーを使い、
    # 利用者向けの処理には JWT の検証結果を渡す。write は GET を公開し、更新を管理者に限る。
    def decorate(fn):
        @api_view(methods.split())
        @wraps(fn)
        def view(request, *args, **kwargs):
            if access == "internal":
                if not __import__("hmac").compare_digest(
                    request.headers.get("X-Service-Key", ""), KEY
                ):
                    raise PermissionDenied()
            elif access != "public" and (access != "write" or request.method != "GET"):
                request.actor = identity(request)
                if access in ("admin", "write") and not request.actor.get("admin"):
                    raise PermissionDenied()
            try:
                return Response(fn(request, *args, **kwargs))
            except (ValueError, KeyError, TypeError) as e:
                raise ValidationError(str(e))

        return view

    return decorate


def call(service, url, method="GET", data=None, token=None, timeout=3):
    # 呼び出し先の障害や応答待ちの失敗を、入力の不備と区別して呼び出し元に伝える。
    # タイムアウト時には相手の更新が済んでいる可能性があるため、ここで一律に再送しない。
    headers = {"X-Service-Key": KEY}
    if token:
        headers["Authorization"] = token
    try:
        res = requests.request(
            method, f"http://{service}:8000/{url}", json=data, headers=headers, timeout=timeout
        )
        if res.status_code >= 500:
            raise Unavailable()
        if not res.ok:
            raise ValidationError(res.text[:300])
        return res.json()
    except requests.RequestException as exc:
        raise Unavailable() from exc


def health(request):
    try:
        if os.getenv("DB_HOST"):
            with connection.cursor() as c:
                c.execute("SELECT 1")
        from core import views

        if hasattr(views, "ping"):
            views.ping()
        db.set(1)
        return JsonResponse({"service": settings.SERVICE, "ok": True})
    except Exception:
        db.set(0)
        return JsonResponse({"ok": False}, status=503)


base = [
    path("health", health),
    path("metrics", lambda r: HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)),
]


class Observe:
    def __init__(self, get_response):
        self.next = get_response

    def __call__(self, request):
        start = time.monotonic()
        from .trace import span

        if request.path in ("/metrics", "/health"):
            return self.next(request)
        with span(request.method + " " + request.path, request.headers):
            response = self.next(request)
        if request.path not in ("/metrics", "/health"):
            latency.labels(request.method, str(response.status_code)).observe(
                time.monotonic() - start
            )
        return response


def new_id():
    return str(uuid.uuid4())
