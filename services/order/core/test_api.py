from datetime import timedelta

import pytest
from django.utils import timezone

from .metrics import OrderProgress
from .models import Order
from .views import snapshot


def test_snapshot(monkeypatch):
    item = {"price": 100, "name": "PC", "id": "1"}
    monkeypatch.setattr("core.views.call", lambda *a: [item])
    rows = snapshot({"1": 2})
    item["price"] = 200
    assert rows[0]["price"] == 100


@pytest.mark.django_db
def test_order_progress_tracks_the_oldest_update_in_each_automated_state():
    now = timezone.now()
    for index, (mode, state, age) in enumerate(
        [
            ("orchestration", "PAYING", 40),
            ("orchestration", "PAYING", 5),
            ("choreography", "CONFIRMED", 35),
            ("choreography", "COMPLETED", 100),
            ("orchestration", "SHIPPING", 150),
            ("orchestration", "CANCELLED", 200),
        ]
    ):
        order = Order.objects.create(
            owner="fixture", key=str(index), items=[], total=1, mode=mode, state=state
        )
        Order.objects.filter(pk=order.pk).update(updated=now - timedelta(seconds=age))

    (metric,) = OrderProgress().collect()
    ages = {
        (sample.labels["mode"], sample.labels["state"]): sample.value for sample in metric.samples
    }
    assert ages["orchestration", "PAYING"] == pytest.approx(40, abs=1)
    assert ages["choreography", "CONFIRMED"] == pytest.approx(35, abs=1)
    assert ages["orchestration", "CREATED"] == 0
    assert not {"COMPLETED", "SHIPPING", "CANCELLED"} & {state for _, state in ages}


def test_checkout_options():
    from .views import Checkout

    old = Checkout(data={"address": "東京"})
    assert old.is_valid() and old.validated_data["shipping_method"] == "standard"
    for field in ("postal_code", "shipping_method", "payment_method"):
        assert not Checkout(data={"address": "東京", field: "invalid"}).is_valid()
