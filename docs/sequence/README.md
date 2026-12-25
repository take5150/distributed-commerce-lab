# シーケンス

## シナリオをソースから読む

1. [Order の `orders()`](../../services/order/core/views.py) から始める。商品 API から取得した単価を明細に固定し、注文と `OrderCreated` を同じトランザクションで保存する。
2. [Order の `step()`](../../services/order/core/saga.py) で Orchestration を追う。永続化した段階ごとに Inventory の gRPC と Payment の HTTP を呼び、成功なら確定、失敗なら決済取消と在庫返却へ進む。
3. Choreography は下表を上からたどる。Inventory の [`change()`](../../services/inventory/core/stock.py) はイベントと gRPC で共用される。Order は在庫の結果通知を受けるまで `CREATED` で待つ。
4. 各サービスのハンドラーに入る前後の処理は [`shared/outbox.py`](../../shared/outbox.py) と [`shared/events.py`](../../shared/events.py) で確認できる。Outbox を送信し、受信側は処理が終わってから SQS メッセージを削除する。購読先は [LocalStack の初期化](../../infrastructure/localstack/ready.sh) にある。

|イベント|イベントを作る箇所|受信後の処理|
|---|---|---|
|`OrderCreated`|[Order `begin()` → `transition()`](../../services/order/core/saga.py)|[Inventory `handle()`](../../services/inventory/core/consumer.py) が Choreography の在庫を引き当てる|
|`StockHeld`|[Inventory `handle()`](../../services/inventory/core/consumer.py)|[Payment `handle()`](../../services/payment/core/runtime.py) が決済する|
|`StockRejected`|[Inventory `handle()`](../../services/inventory/core/consumer.py)|[Order `handle()`](../../services/order/core/saga.py) が在庫不足で取り消す|
|`PaymentSucceeded` / `PaymentFailed`|[Payment `charge()`](../../services/payment/core/views.py)|[Inventory `handle()`](../../services/inventory/core/consumer.py) が Choreography の引当を確定または返却する|
|`StockCommitted` / `StockReleased`|[Inventory `handle()`](../../services/inventory/core/consumer.py)|[Order `handle()`](../../services/order/core/saga.py) が注文を確定または取り消す|
|`OrderConfirmed`|[Order `transition()`](../../services/order/core/saga.py)|[Shipping `handle()`](../../services/shipping/core/runtime.py) が配送を登録する|
|`ShippingRegistered` / `ShippingStarted`|[Shipping `save()`](../../services/shipping/core/store.py)|[Order `handle()`](../../services/order/core/saga.py) が配送登録で `COMPLETED`、発送で `SHIPPING` に進める|
|`OrderCancelled` / `PaymentCancelled` / `ShippingDelivered`|[Order `transition()`](../../services/order/core/saga.py)、[Payment `void()`](../../services/payment/core/views.py)、[Shipping `save()`](../../services/shipping/core/store.py)|SNS に発行する。購読先は設定されていない|
|`ProductUpdated`|[Product `flush()`](../../services/product/core/runtime.py)|[Search `project()`](../../services/search/core/index.py) が商品の版を使って検索索引を更新する|

引当前の手動取消は [Order の `detail()`](../../services/order/core/views.py) から [`cancel()`](../../services/order/core/saga.py) に進む。Inventory が `RELEASED` を記録する箇所を確認すると、遅れて引当が実行されても在庫が減らない理由を追える。

注文前の会員登録とカート追加は HTTP で進む。登録は [User の `account()`](../../services/user/core/views.py)、カートへの数量保存は [Cart の `cart()`](../../services/cart/core/views.py) から読める。

## Orchestration

```mermaid
sequenceDiagram
 actor U as 利用者
 participant B as BFF
 participant O as Order
 participant I as Inventory
 participant P as Payment
 participant Q as SNS/SQS
 participant S as Shipping
 U->>B: 注文 + 冪等キー
 B->>O: JWTと明細
 O->>O: Product照会後に注文とOutboxを保存
 O-->>B: CREATED
 B-->>U: 注文ID
 O->>I: gRPC reserve
 alt 在庫不足
    I-->>O: REJECTED
    O->>O: CANCELLED
 else 引当成功
    I-->>O: HELD
    O->>P: POST pay
    alt 成功
        P-->>O: PAID
        O->>I: commit
        O->>O: CONFIRMEDとOutbox
        O-->>Q: OrderConfirmed
        Q-->>S: 配送登録
        S-->>Q: ShippingRegistered
        Q-->>O: COMPLETED
    else 失敗または応答期限超過
        opt タイムアウト
           O->>P: 同じ注文IDで再照会
        end
        O->>P: DELETE pay
        O->>I: release
        O->>O: CANCELLED
    end
 end
```

受付後2秒は取消実験のため引当を待つ。オーケストレーターの永続段階は CREATED → HELD → PAYING → PAID → CONFIRMED または PAYING → VOIDING → RELEASING → CANCELLED。各段階で行をロックする。ネットワーク応答が失われても注文IDを再利用する。

## Choreography

```mermaid
sequenceDiagram
 participant O as Order
 participant I as Inventory
 participant P as Payment
 participant S as Shipping
 O-->>I: OrderCreated
 alt 在庫なし
   I-->>O: StockRejected
 else 引当済み
   I-->>P: StockHeld
   alt 決済成功
     P-->>I: PaymentSucceeded
     I-->>O: StockCommitted
     O-->>S: OrderConfirmed
     S-->>O: ShippingRegistered
   else 決済失敗・疑似タイムアウト
     P-->>I: PaymentFailed
     I-->>O: StockReleased
   end
 end
```

破線は各発行元のOutbox、SNS、受信先別のSQSを経由する。Choreographyでは中間状態が各サービスに分かれる。注文のCREATEDは引当前とは限らない。取消はInventoryの引当前だけ成功する。

## 検索の反映

```mermaid
sequenceDiagram
 participant P as Product
 participant M as MongoDB
 participant Q as SNS/SQS
 participant S as Search
 participant E as OpenSearch
 P->>M: 版を増やしてpendingを保存
 P-->>Q: ProductUpdated
 P->>M: 同じ版だけpending解除
 Q-->>S: 購読
 S->>E: external versionを指定してPUT
 E-->>S: 成功または旧版409
 S->>Q: メッセージ削除
```
