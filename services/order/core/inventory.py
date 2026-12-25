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
    # 引当時も返却時も同じ注文 ID と明細を渡す。タイムアウト後に指示を再送しても、
    # Inventory が既存の引当を識別できる。通常は gRPC、比較用の設定では HTTP で呼び出す。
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
