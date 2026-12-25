import requests
import re
from django.http import HttpResponse, JsonResponse
from django.urls import path
from django.shortcuts import render
from strawberry.django.views import GraphQLView
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from shared.observations import page_offset, PAGE_SIZE
from shared.http import identity, PermissionDenied, call, Unavailable, ValidationError
from .dependencies import optional_read, remaining_time
from .schema import schema

allowed = {
    "user": "login register addresses me",
    "cart": "cart",
    "product": "products categories images",
    "order": "orders options",
    "inventory": "stock",
    "shipping": "shipments",
    "payment": "payments",
    "search": "search",
}


def proxy(r, service, url):
    """公開 API のリクエストを、指定されたサービスの HTTP API に中継する。

    Nginx が受けた POST /api/order/orders は Django の URL ルートで
    service="order" と url="orders" に分かれ、POST http://order:8000/orders に転送される。
    """
    # 公開を許可したサービスとルートを照合してから転送先を組み立てる。
    root = url.split("/")[0]
    if root not in allowed.get(service, "").split() or not re.fullmatch(r"[a-zA-Z0-9_/-]+", url):
        return HttpResponse(status=404)
    # ログイン・登録と公開参照では JWT を省略できる。提示された JWT は公開参照でも検証する。
    if r.headers.get("Authorization") or not (
        root in ("login", "register")
        or (r.method == "GET" and service in ("inventory", "product", "search"))
    ):
        try:
            identity(r)
        except PermissionDenied:
            return JsonResponse({"detail": "ログインしてください"}, status=401)
    # 下流で使うヘッダーだけ渡す。Order は購入者の JWT と冪等キーをここから受け取る。
    headers = {
        k: r.headers[k]
        for k in ("Authorization", "Idempotency-Key", "Content-Type")
        if k in r.headers
    }

    def fetch(timeout):
        # 通常の転送と、残り時間に合わせて待ち時間を短くする在庫・配送の参照で同じ転送処理を使う。
        # 元のメソッド、クエリ文字列、本文を引き継いで別の HTTP リクエストを送る。
        # 本文と Content-Type を維持するので、同じ経路で JSON と画像アップロードを扱える。
        return requests.request(
            r.method,
            f"http://{service}:8000/{url}",
            params=r.GET.urlencode(),
            headers=headers,
            data=r.body,
            timeout=timeout,
            allow_redirects=False,
        )

    try:
        if r.method == "GET" and service in ("inventory", "shipping") and url != "shipments/manage":
            # 補助情報の参照が遅いときは待ち時間を制限する。失敗を在庫ゼロや配送なしと混同しない。
            res = optional_read(service, lambda deadline: fetch(remaining_time(deadline)))
            if res is None:
                raise Unavailable()
        else:
            res = fetch(10)
        # 下流のステータスコード、本文、Content-Type をブラウザへの応答に使う。
        return HttpResponse(
            res.content,
            status=res.status_code,
            content_type=res.headers.get("Content-Type", "application/json"),
        )
    except (requests.RequestException, Unavailable):
        return JsonResponse({"detail": "サービスに接続できません"}, status=503)


query_view = GraphQLView.as_view(schema=schema, graphql_ide=None)


def graphql(request):
    if request.method == "GET" and not request.GET.get("query"):
        return render(request, "query.html")
    return query_view(request)


delivery_tables = {"core_outbox": "送信記録", "core_receipt": "受信記録"}


def postgres(service, tables):
    return dict(
        service=service, engine="PostgreSQL", name=f"{service}-pg / {service}", tables=tables
    )


stores = {
    "user": postgres("user", {"auth_user": "ユーザー", "core_address": "配送先"}),
    "product": dict(
        service="product",
        engine="MongoDB",
        name="mongo / catalog",
        tables={"products": "商品原本", "categories": "カテゴリ"},
    ),
    "objects": dict(
        service="product",
        engine="S3",
        name="objects / lab-products",
        tables={"objects": "商品画像"},
    ),
    "cart": dict(
        service="cart", engine="Redis", name="redis", tables={"carts": "カート（cart:*）"}
    ),
    "inventory": postgres(
        "inventory", {"core_stock": "在庫", "core_reservation": "引当", **delivery_tables}
    ),
    "order": postgres("order", {"core_order": "注文", **delivery_tables}),
    "payment": postgres("payment", {"core_payment": "模擬決済", **delivery_tables}),
    "shipping": dict(
        service="shipping", engine="DynamoDB", name="dynamo", tables={"shipments": "配送・履歴"}
    ),
    "search": dict(
        service="search", engine="OpenSearch", name="opensearch", tables={"products": "商品検索"}
    ),
}


@never_cache
@require_GET
def db_status(request, store=None, table=None):
    try:
        actor = identity(request)
    except PermissionDenied:
        return JsonResponse({"detail": "ログインしてください"}, status=401)
    if not actor.get("admin"):
        return JsonResponse({"detail": "管理者権限が必要です"}, status=403)
    if store is None:
        return JsonResponse({"stores": stores, "pageSize": PAGE_SIZE})
    if store not in stores:
        return HttpResponse(status=404)
    source = stores[store]
    if table is not None:
        if table not in source["tables"]:
            return HttpResponse(status=404)
        try:
            page = page_offset(request) // PAGE_SIZE + 1
        except ValidationError:
            return JsonResponse({"detail": "ページ番号が不正です"}, status=400)
        endpoint = f"internal/db-rows/{table}?page={page}"
    else:
        endpoint = "internal/image-status" if store == "objects" else "internal/db-status"
    try:
        return JsonResponse(call(source["service"], endpoint, timeout=5))
    except (Unavailable, ValidationError):
        return JsonResponse({"detail": "データを取得できません"}, status=503)


routes = [
    path("api/db-catalog", db_status),
    path("api/db-rows/<slug:store>/<slug:table>", db_status),
    path("api/db-status/<str:store>", db_status),
    path("api/<str:service>/<path:url>", proxy),
    path("graphql", graphql),
    path("", lambda r: render(r, "index.html")),
]
