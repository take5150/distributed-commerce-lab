from django.db import transaction
from .models import Reservation, Stock


@transaction.atomic
def change(action, order_id, items):
    row, _ = Reservation.objects.select_for_update().get_or_create(
        id=order_id, defaults={"items": items}
    )
    if row.items != items:
        raise ValueError("注文内容不一致")
    if action == "abort":
        if row.state != "NEW":
            return row.state
        action = "release"
    if action == "reserve" and row.state == "NEW":
        if not items or any(type(q) is not int or q < 1 for q in items.values()):
            raise ValueError("数量不正")
        stocks = list(Stock.objects.select_for_update().filter(pk__in=items).order_by("id"))
        if len(stocks) != len(items) or any(s.available < items[s.id] for s in stocks):
            row.state = "REJECTED"
        else:
            for s in stocks:
                s.available -= items[s.id]
                s.version += 1
                s.save()
            row.state = "HELD"
    elif action == "release" and row.state in ("NEW", "HELD"):
        if row.state == "HELD":
            for s in Stock.objects.select_for_update().filter(pk__in=items).order_by("id"):
                s.available += items[s.id]
                s.version += 1
                s.save()
        row.state = "RELEASED"
    elif action == "commit" and row.state == "HELD":
        row.state = "COMMITTED"
    elif row.state == "NEW":
        raise ValueError("未引当")
    row.save()
    return row.state
