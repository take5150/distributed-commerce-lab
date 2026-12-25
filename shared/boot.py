import importlib
import importlib.util


def post_worker_init(worker):
    from shared.trace import setup

    setup()
    if importlib.util.find_spec("core.runtime"):
        importlib.import_module("core.runtime").start()
