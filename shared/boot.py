import importlib
import importlib.util


def post_worker_init(worker):
    # Gunicorn のワーカーが起動した時点で、そのサービスの常駐処理を一度だけ開始する。
    # HTTP リクエストが来ない間も、キューの受信や未送信イベントの発行を続けられる。
    from shared.trace import setup

    setup()
    if importlib.util.find_spec("core.runtime"):
        importlib.import_module("core.runtime").start()
