import pytest
from .stock import change, Stock


@pytest.mark.django_db
def test_once():
    Stock.objects.create(pk="p", available=1)
    for _ in range(2):
        assert change("reserve", "a", {"p": 1}) == "HELD"
    assert change("reserve", "b", {"p": 1}) == "REJECTED"
    for _ in range(2):
        assert change("release", "a", {"p": 1}) == "RELEASED"
    assert Stock.objects.get().available == 1


@pytest.mark.django_db(transaction=True)
def test_race():
    from concurrent.futures import ThreadPoolExecutor
    from django.db import connections

    Stock.objects.create(pk="x", available=1)

    def compete(i):
        try:
            return change("reserve", str(i), {"x": 1})
        finally:
            connections.close_all()

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(compete, range(8))).count("HELD") == 1
    assert Stock.objects.get().available == 0
