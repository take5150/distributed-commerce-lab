from shared.events import subscribe
from .index import init, project


def start():
    init()
    subscribe(project)
