# イベント仕様 v1

SNSトピック commerce、SQS標準キュー、RawMessageDelivery を使用する。MessageAttributes.event でフィルタする。共通形式は [JSON Schema](v1.json) で送受信時に検証する。破壊的変更では新しい版と移行中の併読を用意する。

|発行元|イベント|購読キューと処理|
|---|---|---|
|Product|ProductUpdated|search が商品を投影。id、version、name、category、price、attributes、任意のbrand/description/image/deleted|
|Order|OrderCreated|inventory がコレオグラフィのとき引当|
|Inventory|StockHeld|payment が模擬決済|
|Inventory|StockRejected、StockReleased、StockCommitted|order が取消または確定|
|Payment|PaymentSucceeded、PaymentFailed|inventory がコレオグラフィのとき確定または解放|
|Order|OrderConfirmed|shipping が配送登録|
|Shipping|ShippingRegistered、ShippingStarted|order が配送登録済み・発送済みに更新|
|Order・Payment・Shipping|OrderCancelled、PaymentCancelled、ShippingDelivered|通知・拡張用。現行の自動処理に購読者なし|

注文関連は data に id、owner、mode、scenario、total、items を格納。itemsは商品IDと数量の対応。PaymentCancelledはidのみ。配送関連は id、status、at、version。v1 の追加可能な項目として注文関連に payment_method、shipping_method を含め、従来のイベントでは card、standard を使う。宛名・郵便番号・住所とJWTはメッセージに載せない。traceにはW3C traceparentを伝播する。

```json
{"version":1,"event":"OrderCreated","event_id":"evt-1","data":{"id":"order-1","owner":"7","mode":"choreography","scenario":"success","total":2000,"items":{"sku-1":2}},"trace":{}}
```

RDBは業務更新とOutboxを同一トランザクションに入れ、SNS成功後にsentを設定。受信側はReceiptの一意キーと業務更新を一括コミットし、成功後にSQSから削除する。重複は処理済みとみなす。MongoDBは最終版の変更を集約し版が一致したときだけ送信済みにする。OpenSearchは版番号、配送は注文IDと条件付き更新で重複を防ぐ。発送通知が登録通知より先に届いても注文状態を戻さない。

SQSの可視性タイムアウトは8秒。失敗時は削除せず、最大5回受信後に各キューの -dlq へ隔離する。受信処理の停止中に未送信のOutboxが残っても再開時に再走査する。完全な一度限り配送は仮定しない。
