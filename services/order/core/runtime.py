from prometheus_client import REGISTRY
from shared.events import loop
from shared.outbox import run
from .metrics import OrderProgress
from .saga import handle, advance


def start():
    REGISTRY.register(OrderProgress())
    run(handle)
    loop(advance, 0.2)
