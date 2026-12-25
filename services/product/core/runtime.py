from . import repository as repo
from shared.events import event, loop, publish
from shared.trace import span


def flush():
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
    repo.init()
    loop(flush)
