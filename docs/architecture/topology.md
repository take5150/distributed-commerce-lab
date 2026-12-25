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

## 同期照会の縮退

Gateway は補助情報の Inventory と Shipping の読み取りに、それぞれ Gunicorn ワーカーあたり2件の並行上限を設ける。GraphQL と商品・注文画面からの REST GET で同じ枠を使う。枠が埋まっているときは直ちに縮退し、取得には1.5秒を目安とした時間枠を設ける。比較用の在庫個別取得も各呼び出しの前に残り時間を確認する。GraphQL は接続障害や下流の5xxで本体を返し、認証・入力のエラーは呼び出し元へ返す。上限到達と補助照会の通信失敗は `lab_gateway_dependency_degraded_total` で依存先と理由ごとに集計する。

商品詳細と注文履歴のブラウザ画面でも補助GETを1.8秒で打ち切り、本体と取得できなかった項目を表示する。在庫が取得できない間はカート追加を無効にする。

## システム全体図の設計

[全体図](http://localhost:8095/#flow) は Gateway の画面内で動作する。9サービスと各ストアの配置を固定し、選択した通信の方向と書き込み先を強調する。実行中の各サービスに問い合わせず、架空の取引をブラウザで再生するため、ログインやサービス間のDB参照を必要としない。

- `services/gateway/core/templates/flow-scenarios.js` が[処理順](../sequence/README.md)と[イベント仕様](../../contracts/events/README.md)に沿って送信元、受信先、メッセージ例、主要項目の更新を定義する。シナリオ内の初期値に差分を順に適用し、戻る操作でもその時点の状態を再現する。
- `flow-calls.js` は各場面をサービス別の関数呼び出しに分け、説明・実行後の保存状態・図の経路を対応づける。関数名は原則として各サービスの `core/` からの相対名で、共通処理には `shared` を付ける。関数を選ぶと実行直後に移動し、途中から再開できる。トランザクション内の未確定データは表示しない。
- Gunicorn ワーカーの `shared.boot.post_worker_init()` が各サービスの `core.runtime.start()` を呼ぶ。`shared.events.subscribe()` の常駐スレッドは受信側から SQS に問い合わせる。図では受信要求と削除要求で経路を逆向きに使い、受信応答と区別する。Order・Inventory・Payment は `shared.outbox.run()` 内の `once()` で受信記録と業務更新を一緒に確定する。Shipping と Search はそれぞれ注文IDと商品版で重複に対処する。
- `flow.js` は場面を選ぶとその処理の終了時点を表示する。再生時は同期呼出先の保存と応答後の呼出元の更新を分ける。非同期では SNS への発行後に送信記録を更新し、SQS から受信後に受信先の更新を表示する。購読先のない通知は SNS で止める。画面の時間配分と配送順は説明用の一例である。
- 一覧は Choreography と商品更新の例を含む全シナリオからイベント名を重複なく集める。購読条件や処理を変更するときは `infrastructure/localstack/ready.sh`、`contracts/events/v1.json`、該当サービスの処理と例を照合する。

## DB状態の集計

[DB状態](http://localhost:8095/#databases) は管理者が開いたときと「再取得」を押したときに、ストアごとに独立して Gateway へ GET を送る。Gateway は JWT の管理者権限を検査し、固定した宛先にサービスキーを付けて問い合わせる。各サービスは自分のストアだけを読み、件数などの数値を返す。ユーザー名、住所、カートのキーや保存内容は返さない。Gateway は集計をキャッシュしない。

- PostgreSQL は user、inventory、order、payment ごとに集計する。引当・注文・決済は状態別件数と未送信の Outbox 件数も表示する。
- Redis は選択中のDBのキー総数、サーバーの使用メモリ、カートの設定有効期間を表示する。MongoDB の公開商品数と OpenSearch の検索対象数は論理削除を除き、非同期反映中は差が生じる。
- LocalStack の DynamoDB は配送本体と履歴・未送信イベントを分け、S3 は画像の数と合計サイズを集計する。どちらもページを順に全件取得するため、ローカルの小規模データを想定している。
- 取得成功は集計が返ったことを示す。各値の取得時点は異なる。下流の通信失敗やタイムアウト（5秒）は該当カードに取得失敗と表示し、ほかの結果は維持する。

## サービス別データ閲覧

Gateway の `/api/db-catalog` が画面と転送先の共通の一覧を返す。管理者の GET に限り `/api/db-rows/{store}/{table}` から所有サービスの内部APIを呼び出す。Gateway は一覧に含まれる組み合わせとページ番号を検証し、所有サービスも対象と列を固定する。任意のSQLや列指定は受け付けない。shared の観測処理はページ分割と列の投影を共通化し、モデル・接続先は各サービスが決める。

表の1ページは25行で、次の1件の有無から「次へ」を制御する。並び順は所有サービスがページ分割の前に決める。作成日時などを確認できる表は新しい順で、詳しい基準は[データ設計](../database/README.md#db状態一覧の日時と並び順)に記載する。DynamoDB は Scan、S3 はオブジェクト一覧から取得した全体を並べてから対象ページを返す。Redis は cart:* を SCAN してキー順に並べ、対象ページのハッシュと残りTTLを取得する。小規模なローカル環境を想定しており、更新中にはページ間で行が重複・移動する場合がある。ブラウザの検索は表示ページのみに適用し、「再取得」は先頭ページを開き直す。
