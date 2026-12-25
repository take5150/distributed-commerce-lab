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
2. 商品名・ブランド・説明文で検索し、価格順に並べ替えられます。商品をカートに入れ、注文確認で架空の配送先を入力してください。ログイン後、右上のユーザー名から宛名・郵便番号つきの配送先を登録しておくと選択できます。
3. 通常配送（無料）か速達（600円）、模擬のカード決済か電子マネーを選び、合計を確認して注文します。カード番号の入力はありません。「実験設定」でSaga方式と模擬決済結果を指定できます。
4. 注文詳細の自動更新で状態を確認します。成功時は配送登録、失敗・タイムアウト時はキャンセルと在庫の復元を確認できます。カートは注文受付時に空になります。
5. 発送するには `labadmin` でログインし、「配送管理」の「発送待ち」で注文IDを確認して「発送する」を押します。配送は「配達待ち」に移ります。配達後は「配達完了を記録」を押します。購入者は注文詳細を開き直すと模擬追跡番号と最新の配送履歴を確認できます。
6. 管理者の初期パスワードは、生成された .env の `ADMIN_PASSWORD` です。「障害検証」では次の注文条件を設定でき、管理者は在庫も補充できます。

## 商品を登録する

1. `labadmin` でログインし、メニューの「商品登録」を開きます。
2. 商品名、カテゴリ、価格（円）を入力します。ブランド・出版社と商品説明は任意です。商品画像を掲載する場合は、手元の PNG・JPEG・WebP ファイル（4 MB以下）を選びます。属性も任意で入力でき、「商品を登録する」で保存します。
3. 登録後に開く商品詳細で「初期在庫」の数量と「残りわずか」の基準（既定5点）を入力し、「初期在庫を登録する」を押すと購入できるようになります。商品一覧で見つかるまで、検索への反映に少し時間がかかります。

画像は Product がローカルの S3 バケット `lab-products` に保存します。商品詳細から後で画像を追加・差し替えできます。商品登録後に画像のアップロードが失敗したときも、同じ商品詳細から再試行できます。

|画面|用途|
|---|---|
|[DB状態](http://localhost:8095/#databases)|管理者専用。サービス別に9ストアの状態を確認し、18種類の表から保存データを閲覧|
|[システム全体図](http://localhost:8095/#flow)|ログイン不要。サービス間の通信と各DBの更新をサンプルで再生|
|[GraphQL](http://localhost:8095/graphql)|ブラウザ内のトークンを使った一括照会|
|[Grafana](http://localhost:3005/d/commerce)|HTTP、DB、Queue、Saga。匿名で閲覧可|
|[Prometheus](http://localhost:9095/targets)|9サービスの収集状況|
|[注文の滞留アラート](http://localhost:9095/alerts)|30秒以上進まない自動処理段階と Order の収集状態|
|[Jaeger](http://localhost:16686)|order か shipping を選択しトレースを検索|

## DBの保存データを確認する

1. `labadmin` で [DB状態](http://localhost:8095/#databases) を開き、サービス名の横にある表を選びます。例えば [注文](http://localhost:8095/#databases/order/core_order) は新しい順に25件ずつ表示します。
2. 表の日時は日本時間です。検索欄で表示中のページを絞り込めます。「再取得」で先頭ページに戻ります。行を選ぶと、長いIDや商品明細も含めて下にJSON形式で表示します。
3. 左のサービス一覧から別の表に移れます。注文の `id` は引当、決済、配送でも照合できます。配送では同じIDに対して `sk` が `META` の行が現在の状態、`H#` で始まる行が履歴です。

閲覧専用です。パスワード、メールアドレス、配送先の住所本文、イベント本文などは取得しません。商品原本と検索用データには論理削除された行も含まれます。

## システム全体図で在庫返却を比較する

1. [システム全体図](http://localhost:8095/#flow) で「決済失敗」と「Orchestration」を選び、「連続再生」を押します。緑の実線が HTTP・gRPC、紫の破線が SNS・SQS です。図の下の処理を選んで任意の場面にも移動できます。
2. 「在庫を返却」で一時停止し、Inventory を選びます。引当で 10 点から 9 点になった残数が、Order の `release` 指示で 10 点に戻ります。Order は返却の応答を受けて `CANCELLED` になります。
3. 同じ場面で「Choreography」に切り替えます。Inventory は `PaymentFailed` を受けて在庫を返します。この時点の Order はまだ `CREATED` です。「次へ」で `StockReleased` が届くと `CANCELLED` に変わります。

「関数の実行順」で `sqs.receive_message()`、`consumer.handle()`、`sqs.delete_message()` を順に選ぶと、Inventory の常駐スレッドが SQS に問い合わせ、在庫を戻してからメッセージを削除する様子を追えます。「常駐スレッドの起動と再受信」には、起動時の呼び出し順と例外時の動作も載せています。

「メッセージの JSON 例・主要項目」で本文を確認できます。画面下のイベント一覧からも各場面に移動できます。表示は架空の取引で、再生しても注文や在庫は変わりません。実際の注文は「注文履歴」、実行時の通信は Jaeger で確認してください。

表示されたイベント名から実装をたどるには、[シナリオをソースから読む](docs/sequence/README.md#シナリオをソースから読む)を参照してください。

## テストと停止

起動後、プロジェクト直下から実行します。動作試験でテスト用ユーザー・履歴が追加され、ブラウザ試験で在庫が消費されます。

|コマンド|内容|
|---|---|
|`make test` / `make check`|サービス別pytest、Ruff、mypy|
|`make integration` / `make e2e`|認証・画像・注文・取消、2方式×3種類の決済から検索と配送まで|
|`make browser`|Chromiumで会員登録、検索、購入、管理者による商品・画像・初期在庫の登録と手動配送、購入者の配送表示、モバイル幅の検証|
|`make race`|在庫1点への8人同時注文を両方式で検査|
|`make messages`|DLQ、逆順、再送。成功履歴を作ってから実行|
|`make recovery`|決済停止中の注文滞留アラート、Order再起動後の継続検知、決済復帰後の注文完了とアラート解消|
|`make load` / `make bench-db` / `make bench-net`|k6負荷、隔離DB、API比較|
|`make proto`|gRPCコードをホストのgeneratedへ再生成。ビルド中にも自動生成|
|`make stop`|アプリと監視を停止し、DB・LocalStackは保持|
|`make down`|稼働中に画像と配送をバックアップしてコンテナを撤去。次回は `make up && make restore`|

LocalStack 3.8.1 のS3・DynamoDB・SNS・SQSは一時データです。Dockerを終了する前に [運用手順](docs/runbook/README.md) を確認してください。JWT・内部通信用キーを共有し、内部通信は平文、管理画面はローカル向けです。公開環境では利用しないでください。

## 設計資料

- [全体計画と完了条件](docs/architecture/plan.md)・[責務とネットワーク](docs/architecture/topology.md)・[検証記録](docs/architecture/verification.md)
- [DB設計](docs/database/README.md)・[API仕様](contracts/openapi/README.md)・[イベント仕様](contracts/events/README.md)・[gRPC](contracts/proto/inventory.proto)
- [契約の互換性チェック](contracts/README.md)
- [シーケンス](docs/sequence/README.md)・[技術選定と不採用条件](docs/adr/README.md)
- [18の実験手順](docs/experiments/README.md)・[測定記録](docs/experiments/results.md)・[復旧手順](docs/runbook/README.md)
