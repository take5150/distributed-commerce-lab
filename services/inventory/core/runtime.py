from concurrent.futures import ThreadPoolExecutor
import grpc
import inventory_pb2 as pb
import inventory_pb2_grpc as rpc
from django.db import connections
from shared.http import KEY
from .stock import change, Stock


server: grpc.Server


class Server(rpc.InventoryServicer):
    def Change(self, request, context):
        # 内部呼び出しのキーを検査してから、イベント受信と共通の在庫処理に渡す。
        # gRPC は Django の HTTP 処理を通らないため、例外時も finally で DB 接続を閉じる。
        if dict(context.invocation_metadata()).get("service-key") != KEY:
            context.abort(grpc.StatusCode.PERMISSION_DENIED, "unauthorized")
        try:
            return pb.Status(state=change(request.action, request.id, dict(request.items)))
        finally:
            connections.close_all()

    def Get(self, request, context):
        try:
            return pb.Stocks(
                available=dict(
                    Stock.objects.filter(pk__in=request.ids).values_list("pk", "available")
                )
            )
        finally:
            connections.close_all()


def start():
    # Order からの直接指示を受ける gRPC サーバーと、SQS を読む購読処理を同じワーカーで起動する。
    global server
    server = grpc.server(ThreadPoolExecutor(max_workers=8))
    rpc.add_InventoryServicer_to_server(Server(), server)
    server.add_insecure_port("0.0.0.0:50051")
    server.start()
    from shared.outbox import run
    from .consumer import handle

    run(handle)
