from typing import cast
from .views import update, db
from shared.http import new_id


def test_ttl():
    key = "test:" + new_id()
    assert update(keys=[key], args=["a", 2, "POST", 10]) == 2
    assert update(keys=[key], args=["a", 1, "POST", 10]) == 3
    assert not update(keys=[key], args=["a", 999, "POST", 10])
    assert 0 < cast(int, db.ttl(key)) <= 10
