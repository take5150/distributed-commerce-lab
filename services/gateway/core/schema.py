import strawberry
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    JSON = Any
else:
    from strawberry.scalars import JSON
from strawberry.types import Info
from urllib.parse import urlencode
from shared.http import call, identity


@strawberry.type
class Product:
    id: str
    name: str
    price: int
    attributes: JSON
    category: str
    available: int


@strawberry.type
class Order:
    id: str
    total: str
    state: str
    items: JSON
    shipping: JSON | None


def products(ids=None, batch=True):
    rows = call("product", "products?" + urlencode({"ids": ",".join(ids or [])}))

    def fetch(keys):
        return call("inventory", "stock?" + urlencode({"ids": ",".join(keys)}))

    stocks = (
        fetch([r["id"] for r in rows]) if batch else [s for r in rows for s in fetch([r["id"]])]
    )
    available = {s["id"]: s["available"] for s in stocks}
    return [
        Product(
            **{k: r[k] for k in ("id", "name", "price", "category", "attributes")},
            available=available.get(r["id"], 0),
        )
        for r in rows
    ]


def orders(request, pk=None):
    identity(request)
    token = request.headers["Authorization"]
    rows = (
        [call("order", f"orders/{pk}", token=token)] if pk else call("order", "orders", token=token)
    )
    shipping = (
        call(
            "shipping",
            "shipments?" + urlencode({"ids": ",".join(r["id"] for r in rows)}),
            token=token,
        )
        if rows
        else []
    )
    by_id = {s["id"]: s for s in shipping}
    return [
        Order(
            id=r["id"],
            state=r["state"],
            items=r["items"],
            total=str(r["total"]),
            shipping=by_id.get(r["id"]),
        )
        for r in rows
    ]


@strawberry.type
class Query:
    @strawberry.field
    def products(self, ids: list[str] | None = None, batch: bool = True) -> list[Product]:
        return products(ids, batch)

    @strawberry.field
    def product(self, id: str) -> Product | None:
        return next(iter(products([id])), None)

    @strawberry.field
    def orders(self, info: Info) -> list[Order]:
        return orders(info.context.request)

    @strawberry.field
    def order(self, info: Info, id: strawberry.ID) -> Order:
        import uuid

        return orders(info.context.request, str(uuid.UUID(id)))[0]


schema = strawberry.Schema(query=Query)
