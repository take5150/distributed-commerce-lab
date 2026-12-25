from prometheus_client import REGISTRY
from shared.events import loop
from shared.outbox import run
from .metrics import OrderProgress
from .saga import handle, advance


def start():
    # 配送などの通知は両方式で受け取る。別スレッドの advance は Order が進行を管理する注文だけを巡回する。
    REGISTRY.register(OrderProgress())
    run(handle)
    loop(advance, 0.2)
