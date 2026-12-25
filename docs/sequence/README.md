# シーケンス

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
