from . import repository as repo
from shared.events import event, loop, publish
from shared.trace import span


def flush():
    # 未発行の商品から最新の内容を読み出す。同じ商品の複数の更新がまとまっても、
    # 検索側は受け取った版の文書全体を使って索引を更新できる。
    pending = repo.items.find({"pending": True}, {"_id": 0, "pending": 0}).limit(50)
    for document in pending:
        trace = document.pop("trace", {})
        with span("product outbox", trace):
            publish(event("ProductUpdated", document))
        # 発行中に次の版が保存された場合は、その版の pending を残す。
        repo.items.update_one(
            {"id": document["id"], "version": document["version"]}, {"$set": {"pending": False}}
        )


def start():
    # 索引を準備してから、HTTP の更新処理とは別に pending の商品を定期的に探す。
    repo.init()
    loop(flush)
