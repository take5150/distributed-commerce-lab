# 運用と復旧

## 起動と通常停止

1. プロジェクト直下で `make up`。WSL内で改行コードLFを保持する。初期化が動かない場合は `chmod +x infrastructure/localstack/ready.sh` を確認する。
2. `make status` と `curl -fsS http://localhost:8095/health` で入口を確認。各アプリやDBにホスト側ポートはない。個別は `docker compose logs --tail 80 order inventory payment` などで追う。起動に失敗した場合はメモリ、空きポート、Dockerのログを確認する。
3. 通常の一時停止は `make stop`、再開は `make up`。インフラは動き続ける。全停止する場合は注文と配送処理を完了させ、書き込みのない状態で `make down` を使う。既にstop済みなら先に起動する。
4. `make down` は所有サービスごとにS3画像とDynamoDBの項目を results/localstack へ書き出した後にコンテナを撤去する。次回は `make up && make restore`。画像を元のキーに戻し、配送は既存キーを上書きせず、最後にOutboxと商品を再送する。バックアップは平文なのでGitに入れない。PG、Redis、MongoDB、OpenSearch、監視の名前付きボリュームは保持する。データが必要なら `down -v` は使わない。

## 障害の切り分け

- 注文が進まない場合はGrafanaのSaga・リトライを確認しJaegerで order を検索する。決済停止なら `docker compose start payment`。Order再起動は `docker compose restart order`。同じ注文IDで永続段階を再実行するため、別キーで新しい注文を作らない。
- イベント未着は `docker compose logs --tail 100 bus search shipping` と `docker compose exec bus awslocal sqs list-queues` で確認。DLQ調査は `docker compose exec bus awslocal sqs get-queue-url --queue-name search-dlq` でURLを取得し、同コンテナのawslocal sqs receive-messageで内容を確認する。原因除去後に有効なメッセージだけ同じ本文・event_idのまま元キューへsend-messageし、成功を確認してDLQ側をdelete-messageする。未知の版や不正データをそのまま戻さない。
- SNS/SQSが作り直された場合は `docker compose up -d --wait bus` 後に `make replay`。SQLの送信済みフラグと商品のpendingを再設定する。受信済みキーを維持し、同一注文の再課金を避ける。大量再送になるため学習用の少量データで行う。配送登録済みだが注文がCONFIRMEDに残る場合は発送処理でShippingStartedを発行して注文状態を確認する。
- 検索だけ古い場合は `docker compose restart search`、必要に応じて `make replay`。既存の版は409で無視される。商品詳細で原本を照合する。
- Docker自体を突然終了するとLocalStackのキュー、DLQ、未退避画像、配送履歴が失われる場合がある。直近の `make backup` があれば `make restore`。バックアップのない画像や過去の配送状態はOutboxだけでは再現できない。初期化失敗時に空のバックアップで上書きしない。
- ユーザーDBでは現在の管理者パスワードを保持する。.env再生成で既存DBの認証情報は切り替わらない。元の.envとボリュームを対応させて保管する。
