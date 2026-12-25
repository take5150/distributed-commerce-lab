import pytest
from .views import charge, void
from shared.outbox import Outbox


@pytest.mark.django_db
def test_payment():
    d = {"scenario": "failure", "id": "1", "total": 300, "payment_method": "wallet"}
    assert charge(d) == ("FAILED", True)
    from .models import Payment

    assert Payment.objects.get().payment_method == "wallet"
    assert charge(d) == ("FAILED", False)
    void("1")
    void("1")
    assert Outbox.objects.count() == 2
