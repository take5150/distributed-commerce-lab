from shared.events import subscribe
from .index import init, project


def start():
    # 受信直後から書き込めるよう、検索索引を準備してから project を購読処理に登録する。
    init()
    subscribe(project)
