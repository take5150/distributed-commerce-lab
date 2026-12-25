# Distributed Commerce Lab

Django 5.2 LTS と Docker Compose で動かすローカルの分散EC実験環境です。PC、衣服、書籍の6商品を用意しています。外部決済と実AWSは使いません。住所やメールには架空の値を使ってください。

## 起動

Windows 11 の WSL2 Ubuntu 24.04 で Docker Engine または Docker Desktop の WSL 統合、Compose、Python 3、GNU Make を用意します。初回はイメージとPythonパッケージの取得にネットワークが必要です。実行環境のメモリは16 GiBで確認しました。

```bash
cd ~/distributed-commerce-lab
make up
make status
```

`make up` は未作成のときだけ .env を生成し、ビルド、マイグレーション、起動待ち、商品と在庫の登録を行います。初回の商品表示には検索同期の時間がかかります。設定例のパスワードをそのまま使わず、生成した .env は手元に保管してください。

1. [商品一覧](http://localhost:8095/)の「ログイン」でユーザー名と8文字以上のパスワードを入力し、「新規登録して始める」を押します。
2. 商品をカートに入れ、注文確認で架空の住所、Saga方式、模擬決済結果を指定します。
3. 注文詳細の自動更新で状態を確認します。成功時は配送登録、失敗・タイムアウト時はキャンセルと在庫の復元を確認できます。カートは注文受付時に空になります。
4. 「障害検証」では次の注文条件を設定できます。管理者は在庫補充もできます。管理者名は `labadmin`、初期パスワードは生成された .env の `ADMIN_PASSWORD` です。管理者自身で作成した注文の詳細から発送・配達を進められます。他人の配送更新は管理者APIを使います。

|画面|用途|
|---|---|
|[GraphQL](http://localhost:8095/graphql)|ブラウザ内のトークンを使った一括照会|
|[Grafana](http://localhost:3005/d/commerce)|HTTP、DB、Queue、Saga。匿名で閲覧可|
|[Prometheus](http://localhost:9095/targets)|9サービスの収集状況|
|[Jaeger](http://localhost:16686)|order か shipping を選択しトレースを検索|

## テストと停止

起動後、プロジェクト直下から実行します。動作試験でテスト用ユーザー・履歴が追加され、ブラウザ試験で在庫が消費されます。

|コマンド|内容|
|---|---|
|`make test` / `make check`|サービス別pytest、Ruff、mypy|
|`make integration` / `make e2e`|認証・画像・注文・取消、2方式×3種類の決済から検索と配送まで|
|`make browser`|Chromiumで登録、検索、購入、配送表示、モバイル幅の検証|
|`make race`|在庫1点への8人同時注文を両方式で検査|
|`make messages` / `make recovery`|DLQ、逆順、再送、決済停止中の注文プロセス再起動。成功履歴を作ってから実行|
|`make load` / `make bench-db` / `make bench-net`|k6負荷、隔離DB、API比較|
|`make proto`|gRPCコードをホストのgeneratedへ再生成。ビルド中にも自動生成|
|`make stop`|アプリと監視を停止し、DB・LocalStackは保持|
|`make down`|稼働中に画像と配送をバックアップしてコンテナを撤去。次回は `make up && make restore`|

LocalStack 3.8.1 のS3・DynamoDB・SNS・SQSは一時データです。Dockerを終了する前に [運用手順](docs/runbook/README.md) を確認してください。JWT・内部通信用キーを共有し、内部通信は平文、管理画面はローカル向けです。公開環境では利用しないでください。

## 設計資料

- [全体計画と完了条件](docs/architecture/plan.md)・[責務とネットワーク](docs/architecture/topology.md)・[検証記録](docs/architecture/verification.md)
- [DB設計](docs/database/README.md)・[API仕様](contracts/openapi/README.md)・[イベント仕様](contracts/events/README.md)・[gRPC](contracts/proto/inventory.proto)
- [シーケンス](docs/sequence/README.md)・[技術選定と不採用条件](docs/adr/README.md)
- [18の実験手順](docs/experiments/README.md)・[測定記録](docs/experiments/results.md)・[復旧手順](docs/runbook/README.md)
