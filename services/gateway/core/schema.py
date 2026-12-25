from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

import strawberry
from strawberry.types import Info
from shared.http import call, identity

from .dependencies import optional_read, remaining_time

if TYPE_CHECKING:
    JSON = Any
else:
    from strawberry.scalars import JSON


@strawberry.type
class Product:
    id: str
    name: str
    brand: str
    description: str
    price: int
    attributes: JSON
    category: str
    available: int = strawberry.field(deprecation_reason="Use availableQuantity for unknown stock.")
    available_quantity: int | None


@strawberry.type
class Order:
    id: str
    total: str
    shipping_fee: int
    shipping_method: str
    payment_method: str
    state: str
    items: JSON
    shipping: JSON | None
    shipping_unavailable: bool


def products(ids=None, batch=True):
    rows = call("product", "products?" + urlencode({"ids": ",".join(ids or [])}))

    def fetch_stocks(deadline):
        def fetch(keys):
            return call(
                "inventory",
                "stock?" + urlencode({"ids": ",".join(keys)}),
                timeout=remaining_time(deadline),
            )

        return (
            fetch([r["id"] for r in rows]) if batch else [s for r in rows for s in fetch([r["id"]])]
        )

    stocks = optional_read("inventory", fetch_stocks) if rows else []
    available = {s["id"]: s["available"] for s in stocks or []}
    return [
        Product(
            **{k: r[k] for k in ("id", "name", "price", "category", "attributes")},
            brand=r.get("brand", ""),
            description=r.get("description", ""),
            available=available.get(r["id"], 0),
            available_quantity=available.get(r["id"], 0) if stocks is not None else None,
        )
        for r in rows
    ]


def orders(request, pk=None):
    identity(request)
    token = request.headers["Authorization"]
    rows = (
        [call("order", f"orders/{pk}", token=token)] if pk else call("order", "orders", token=token)
    )

    def fetch_shipping(deadline):
        return call(
            "shipping",
            "shipments?" + urlencode({"ids": ",".join(r["id"] for r in rows)}),
            token=token,
            timeout=remaining_time(deadline),
        )

    shipping = optional_read("shipping", fetch_shipping) if rows else []
    by_id = {s["id"]: s for s in shipping or []}
    return [
        Order(
            id=r["id"],
            state=r["state"],
            items=r["items"],
            total=str(r["total"]),
            shipping_fee=r.get("shipping_fee", 0),
            shipping_method=r.get("shipping_method", "standard"),
            payment_method=r.get("payment_method", "card"),
            shipping=by_id.get(r["id"]),
            shipping_unavailable=shipping is None,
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
