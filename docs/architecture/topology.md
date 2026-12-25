# サービスとネットワーク

[構成図](plan.md) の各アプリは独立した Django 設定、URL、テスト、WSGI、イメージを持つ。全コンテナで同じ依存ロックをキャッシュし、サービス別の requirements.txt で直接依存を照合する。shared は設定、認証処理、通信、メッセージ配送、観測を担当する。各サービスの業務判断は core 内に置く。

|サービス|責務と他サービスとの境界|所有するストア|
|---|---|---|
|user|パスワード照合、JWT発行、本人情報、配送先|user-pg|
|product|商品原本、カテゴリ、属性、画像キー、検索用イベント|mongo、objects の S3|
|cart|利用者別の一時数量。価格は保持しない|redis|
|inventory|残数、引当、補充、解放、確定|inventory-pg|
|order|価格・配送先スナップショット、注文履歴、状態遷移|order-pg|
|payment|模擬決済結果、取消|payment-pg|
|shipping|配送登録、状態更新、履歴|dynamo の DynamoDB|
|search|商品イベントの検索用投影|opensearch|
|gateway|公開経路、JWT検査、UI、GraphQL結合|なし|

```mermaid
flowchart TB
  H[127.0.0.1] -->|8095| N
  subgraph frontend-network
   N[Nginx] --> G[Gateway]
  end
  subgraph backend-network
   G --> U[User] & P[Product] & C[Cart] & O[Order] & I[Inventory] & S[Shipping] & Q[Search] & M[Payment]
   O --> I & M & P
  end
  U -->|user-db| UP[(user-pg)]
  P -->|product-db| D[(MongoDB)] & A[LocalStack S3]
  C -->|cart-db| R[(Redis)]
  O -->|order-db| OP[(order-pg)]
  I -->|inventory-db| IP[(inventory-pg)]
  M -->|payment-db| MP[(payment-pg)]
  S -->|shipping-db| T[LocalStack DynamoDB]
  Q -->|search-db| E[(OpenSearch)]
  subgraph messaging-network
    B[LocalStack SNS / SQS]
  end
  O & P & I & M & S & Q --- B
  subgraph monitoring-network
    F[Grafana] --> W[Prometheus]
    L[OTel Collector] --> J[Jaeger]
  end
  W --> V[各Djangoのmetrics]
  V --> L
  H -->|3005| F
  H -->|9095| W
  H -->|16686| J
```

フロントとバックの橋渡しはGatewayだけ。DBネットワークは internal で、1つの所有者だけが参加する。LocalStackを3系統に分け、共有メッセージ経路から画像・配送DBへ到達させない。比較用Composeは別プロジェクトで独立したデータを生成する。標準のGunicornは1ワーカー・10スレッドで、起動後に各プロセス内の常駐処理を開始する。メトリクスはプロセス単位で再起動時にリセットされる。
