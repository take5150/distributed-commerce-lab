from .index import query


def test_filters():
    q = query({"attr.color": "blue", "min": "20", "category": "books"})
    assert {"range": {"price": {"gte": 20}}} in q["bool"]["must"]
    assert {"term": {"facets": "color=blue"}} in q["bool"]["must"]
