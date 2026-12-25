from .store import save, history
from shared.http import new_id


def test_duplicate():
    pk = new_id()
    save(pk, "REGISTERED", "test")
    save(pk, "REGISTERED", "test")
    assert len(history(pk)) == 1
