import requests
import re
from django.http import HttpResponse, JsonResponse
from django.urls import path
from django.shortcuts import render
from strawberry.django.views import GraphQLView
from shared.http import identity, PermissionDenied
from .schema import schema

allowed = {
    "user": "login register addresses me",
    "cart": "cart",
    "product": "products categories images",
    "order": "orders",
    "inventory": "stock",
    "shipping": "shipments",
    "payment": "payments",
    "search": "search",
}


def proxy(r, service, url):
    root = url.split("/")[0]
    if root not in allowed.get(service, "").split() or not re.fullmatch(r"[a-zA-Z0-9_/-]+", url):
        return HttpResponse(status=404)
    if r.headers.get("Authorization") or not (
        root in ("login", "register")
        or (r.method == "GET" and service in ("inventory", "product", "search"))
    ):
        try:
            identity(r)
        except PermissionDenied:
            return JsonResponse({"detail": "ログインしてください"}, status=401)
    headers = {
        k: r.headers[k]
        for k in ("Authorization", "Idempotency-Key", "Content-Type")
        if k in r.headers
    }
    try:
        res = requests.request(
            r.method,
            f"http://{service}:8000/{url}",
            params=r.GET.urlencode(),
            headers=headers,
            data=r.body,
            timeout=10,
            allow_redirects=False,
        )
        return HttpResponse(
            res.content,
            status=res.status_code,
            content_type=res.headers.get("Content-Type", "application/json"),
        )
    except requests.RequestException:
        return JsonResponse({"detail": "サービスに接続できません"}, status=503)


query_view = GraphQLView.as_view(schema=schema, graphql_ide=None)


def graphql(request):
    if request.method == "GET" and not request.GET.get("query"):
        return render(request, "query.html")
    return query_view(request)


routes = [
    path("api/<str:service>/<path:url>", proxy),
    path("graphql", graphql),
    path("", lambda r: render(r, "index.html")),
]
