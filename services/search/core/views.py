from django.urls import path
from shared.http import route
from . import index


def ping():
    index.requests.head(index.index, timeout=3).raise_for_status()


@route("GET", "public")
def search(r):
    return index.search(r.GET)


routes = [path("search", search)]
