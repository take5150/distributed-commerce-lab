from typing import cast
from .views import update, db
from shared.http import new_id


def test_ttl():
    key = "test:" + new_id()
    assert update(keys=[key], args=["a", 2, "POST", 10]) == 2
    assert update(keys=[key], args=["a", 1, "POST", 10]) == 3
    assert not update(keys=[key], args=["a", 999, "POST", 10])
    assert 0 < cast(int, db.ttl(key)) <= 10


def test_cart_keeps_first_price_and_reads_old_quantities():
    from .views import unpack

    key = "test:" + new_id()
    db.hset(key, mapping={"a": "1", "b": "3"})
    update(keys=[key], args=["a", 1, "POST", 10, 300])
    update(keys=[key], args=["a", 2, "POST", 10, 500])
    assert unpack(db.hgetall(key)) == {"items": {"a": 4, "b": 3}, "added_prices": {"a": 300}}
