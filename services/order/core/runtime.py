from shared.events import loop
from shared.outbox import run
from .saga import handle, advance


def start():
    run(handle)
    loop(advance, 0.2)
