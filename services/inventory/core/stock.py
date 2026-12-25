from django.db import transaction
from .models import Reservation, Stock


@transaction.atomic
def change(action, order_id, items):
    # gRPC とイベント購読で共用する。注文IDごとに引当行をロックして再実行を直列化する。
    row, _ = Reservation.objects.select_for_update().get_or_create(
        id=order_id, defaults={"items": items}
    )
    if row.items != items:
        raise ValueError("注文内容不一致")
    # 取消要求と引当通知の先着順を引当行で判定する。既に引当済みなら決済に進み得るため、
    # abort は残数を戻さず現在の状態を返し、Order に取消できないことを伝える。
    if action == "abort":
        if row.state != "NEW":
            return row.state
        action = "release"
    if action == "reserve" and row.state == "NEW":
        if not items or any(type(q) is not int or q < 1 for q in items.values()):
            raise ValueError("数量不正")
        # 複数商品を同じ順にロックし、全明細が揃ったときだけ残数を減らす。
        stocks = list(Stock.objects.select_for_update().filter(pk__in=items).order_by("id"))
        if len(stocks) != len(items) or any(stock.available < items[stock.id] for stock in stocks):
            row.state = "REJECTED"
        else:
            for stock in stocks:
                stock.available -= items[stock.id]
                stock.version += 1
                stock.save()
            row.state = "HELD"
    elif action == "release" and row.state in ("NEW", "HELD"):
        # HELD のときだけ残数を戻す。NEW も RELEASED にして遅れて届く引当を防ぐ。
        if row.state == "HELD":
            stocks_to_return = Stock.objects.select_for_update().filter(pk__in=items).order_by("id")
            for stock in stocks_to_return:
                stock.available += items[stock.id]
                stock.version += 1
                stock.save()
        row.state = "RELEASED"
    elif action == "commit" and row.state == "HELD":
        # 引当時に残数を減らしているので、確定時は引当の状態だけを変える。
        row.state = "COMMITTED"
    elif row.state == "NEW":
        raise ValueError("未引当")
    # 残数と引当状態を一緒に確定する。同じ指示の再送時は現在の状態から判断し、増減を繰り返さない。
    row.save()
    return row.state
