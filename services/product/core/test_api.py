from .views import Product


def test_dynamic():
    assert Product(
        data={"name": "PC", "category": "PC", "price": 10, "attributes": {"cpu": "X"}}
    ).is_valid()
    assert not Product(data={"name": "PC", "category": "PC", "price": 0}).is_valid()
