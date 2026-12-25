import os
import grpc
import inventory_pb2 as pb
import inventory_pb2_grpc as rpc
from shared.http import call, KEY
from functools import cache


@cache
def client():
    return rpc.InventoryStub(grpc.insecure_channel("inventory:50051"))


def stock(order, action):
    items = {p["id"]: p["quantity"] for p in order.items}
    if os.environ.get("INVENTORY_PROTOCOL") == "rest":
        return call(
            "inventory", "internal/" + action, "POST", {"id": str(order.id), "items": items}
        )["state"]
    return (
        client()
        .Change(
            pb.ChangeRequest(action=action, id=str(order.id), items=items),
            timeout=3,
            metadata=(("service-key", KEY),),
        )
        .state
    )
