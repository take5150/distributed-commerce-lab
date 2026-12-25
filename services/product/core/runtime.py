from . import repository as repo
from shared.events import event, loop, publish
from shared.trace import span


def flush():
    for doc in repo.items.find({"pending": True}, {"_id": 0, "pending": 0}).limit(50):
        with span("product outbox", doc.pop("trace", {})):
            publish(event("ProductUpdated", doc))
        repo.items.update_one(
            {"id": doc["id"], "version": doc["version"]}, {"$set": {"pending": False}}
        )


def start():
    repo.init()
    loop(flush)
