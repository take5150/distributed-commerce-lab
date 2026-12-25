# Distributed Commerce Lab 全体設計と実装計画

ローカル専用のEC実験環境。外部AWS、実決済、Kubernetesは使わない。各サービスは独立して起動するDjangoプロジェクトで、自分のデータだけを書き込む。金額は円の整数。注文は商品と配送先を複製して保存する。

```mermaid
flowchart LR
 Browser --> Nginx --> Gateway
 Gateway --> User --> UserPG
 Gateway --> Product --> Mongo
 Product --> S3
 Gateway --> Cart --> Redis
 Gateway --> Order --> OrderPG
 Gateway --> Inventory --> InventoryPG
 Order -- gRPC --> Inventory
 Order --> Product
 Order --> Payment --> PaymentPG
 Order --> Shipping --> DynamoDB
 Gateway --> Shipping
 Gateway --> Search --> OpenSearch
 Product & Order & Inventory & Payment & Shipping --> SNS
 SNS --> SQS --> Search & Order & Inventory & Payment & Shipping
```

## フェーズごとの設計と完了条件

1. UserはPostgreSQLで認証、住所を管理。Productはカテゴリ参照と属性埋め込みをMongoDBで管理。登録、JWT、本人の住所、商品CRUDを確認する。
2. CartはRedis Hashと期限、Inventoryは行ロックとバージョン、Orderは注文キーと明細スナップショットを保存。REST経由で引当、確定、在庫不足と再実行を検証する。
3. NginxからBFFへ集約し、GraphQLで在庫・配送を一括取得。引当をgRPCでも行い同じ不変条件を検証する。
4. LocalStackのSNS・購読者別SQS・DLQ・S3と模擬決済を導入。注文の永続状態から再開するオーケストレーションとイベント連鎖のコレオグラフィを比較する。成功、失敗、タイムアウト、重複、停止復旧を確認する。
5. DynamoDBに配送と履歴を条件付き保存。検索専用のOpenSearchを商品イベントで更新。配送、検索反映、画面操作、監視、性能比較を検証する。

各段階でComposeの設定、ビルド、起動、API、テストを点検し、実測と未確認を分けて記録する。最終条件は各サービスの独立性、在庫非負、補償と再開、履歴の不変性、学習手順の再現性。
