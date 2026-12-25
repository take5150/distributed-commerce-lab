# 動作確認
- Phase 1 でComposeビルド、4コンテナのhealthy、UserとProductのpytest計2件、管理者ログイン・匿名書込拒否・属性登録・更新・削除を確認。
- Phase 2 でCompose再ビルドと起動、Cart・Inventory・Orderの計4件、REST注文、重複、品切れを確認。
- Phase 3 で全イメージを再構築し、Nginx経由GraphQL、BFFテスト2件、gRPC経由の再送と品切れを確認。
- Phase 4 でLocalStackの初期化、決済テスト、両方式×成功・失敗・タイムアウトの計6件を確認。
- Phase 5 で20コンテナの起動、検索属性・価格、配送登録、履歴3件、GraphQL結合を含む6ケースを確認。

## 最終確認（2026-12-25 JST）

- 9サービス、DB、入口、LocalStack、監視の計24コンテナを起動。Prometheusのupは9件すべて1。Grafanaのcommerceダッシュボード取得、JaegerでGateway、Product、Order、Inventory、Payment、Shippingを含むトレースを確認した。
- `make test` は9サービス合計11件が成功。`make check` はRuffの整形・静的検査、sharedと各サービスcoreのmypyが成功。Strawberryの内部依存liaの改名による非推奨警告1件あり。
- `make integration`、`make e2e`、`make browser` が成功。画像の登録・読取・削除、他人の注文の拒否、取消と在庫、履歴の価格不変、配送の3段階を確認した。Chromiumは新規登録から購入と配送登録の確認、幅375pxでの横あふれ検査を実行した。
- `make race` は両方式とも8人同時注文で成功1、取消7、在庫0。`make recovery` で決済停止後にOrderを再起動し、決済復帰後に完了を確認。初回は試験クライアントの接続断で中断したため再照会を追加し再実行した。
- `make messages` で重複、逆順、削除後の古い更新、不正メッセージのDLQ移動、再送後の配送登録が1件であることを確認した。
- `make backup`、`make restore` は稼働中の既存項目に対して実行し、読込と再送を確認した。実行時のS3は空で、全ボリューム喪失からの災害復旧は検証していない。
- `make proto` によるホスト側生成とDockerビルド時の生成を確認。[測定記録](../experiments/results.md)にDB比較、通信量・レイテンシ、k6を記録。実AWS、実決済、長期耐久試験は対象外。

## システム全体図（2026-12-25 JST）

- `docker compose config -q`、Gateway の pytest 3件、`make check` が成功。Strawberry の依存パッケージ名に関する既存の非推奨警告が1件あった。
- `make integration`、`make e2e`、`make browser` が成功。両方式の決済成功・失敗・タイムアウト計6件と既存の購入経路を確認。全体図では未ログイン表示、決済失敗時の方式切替、巻き戻し、DB詳細、JSON、停止・再開、配送と検索のイベントへの移動を確認した。
- 注文5シナリオ×2方式と、会員登録・カート追加、商品更新・検索反映の計12通り、116場面を検査。SNS のメッセージ例45件はすべて v1 スキーマを満たし、全14種類の配送先が LocalStack の購読設定と一致した。
- Chromium で幅 320、375、768、1090、1366 px のそれぞれで全116場面を表示し、ページの横あふれ、サービス・SNS・SQS 枠の文字あふれが0件。全14種類のイベントから該当場面へ移動できた。同期引当の再生中は Inventory が残数9点・HELD、Order が CREATED の段階を経て、応答後に Order が HELD になった。

## 管理者による手動発送（2026-12-25 JST）

- 注文確定イベントで配送を `REGISTERED` に登録する。管理者画面では Shipping が所有する DynamoDB テーブルを走査し、現在値が `REGISTERED` または `SHIPPED` の配送を表示する。発送と配達完了は既存の管理者限定 API で更新し、配送履歴と配送イベントを保存する。
- `docker compose config -q`、Gateway の pytest 3件、Shipping の pytest 2件、`make check`、`make integration`、`make e2e` の6シナリオが成功。
- `make browser` で購入者の配送が発送待ちで止まり、購入者の管理一覧取得と発送リクエストが HTTP 403 になることを確認。別セッションの管理者が発送と配達完了を記録でき、購入者の注文詳細に3段階の履歴が表示された。

## DB状態の画面（2026-12-25 JST）

- ローカル Compose の Gateway コンテナから Nginx 経由で管理者として9ストアへ並行リクエストを送信。ログインを除く全応答の取得時間は1回の計測で231 ms、全件 HTTP 200。MongoDB の公開商品と OpenSearch の検索対象は各6件、注文95件、決済64件、Redis は2キー、S3 は画像0件だった。テストの実行やデータ変更で値は変動する。
- Chromium で購入者にはリンクが表示されず、集計APIも403になることを確認。管理者では9件の取得成功と配送完了の内訳を確認。再取得時にブラウザでカート集計だけ503を返すと、8件成功、1件失敗と表示された。幅375pxでページの横あふれなし。
- `docker compose config -q`、9サービスの `make test`（計14件）、`make integration`、`make browser` が成功。Gateway のテストでは既存依存の lia に関する非推奨警告が1件出た。

## サービス別データ閲覧（2026-12-25 JST）

- ローカルの9ストア、全18表で管理者向け取得を確認。注文・在庫・配送・検索などは1ページ目が25行で2ページ目も取得できた。0件の配送先と画像でも列情報を取得できた。各行のキーが表示列と一致し、住所本文、パスワード、イベント本文などの除外対象がないことを確認した。
- Chromium で購入者の表APIが403になること、管理者が新規注文のIDで絞り込み、行の詳細表示、合計金額での並べ替え、商品原本への切り替えができることを確認した。幅375pxでも画面全体の横あふれなし。
- `docker compose config -q`、`make browser`、`make test`（9サービス計15件）、`make integration`、`make check` が成功。既存の lia 非推奨警告が1件。

## 管理者による商品登録（2026-12-25 JST）

- Gateway の「商品登録」画面から既存の Product API に書き込み、返された商品IDで詳細を開く。在庫レコードが未作成なら、詳細から Inventory API に初期数量を登録できる。商品一覧への反映は既存の検索索引の同期に従う。
- Chromium で購入者の直接アクセスに管理者権限の案内が表示され、登録APIは HTTP 403 を返した。管理者では属性の入力エラー時に商品名が保持され、属性2件と初期在庫3点を登録できた。登録後にカート追加が有効になり、検索APIでも商品を取得できた。幅375pxで登録画面と商品詳細に横あふれはなかった。試験商品を削除した後も、Inventory の在庫レコードは残る。
- `docker compose config -q`、Gateway・Product・Inventory の pytest 計8件、`make integration`、`make browser`、`make check` が成功。Gateway の pytest で既存の lia 非推奨警告が1件出た。

## 商品画像のアップロード（2026-12-25 JST）

- ブラウザで選んだ画像を、商品IDの取得後にマルチパートで既存の Product API に送る。Product がローカルの S3 バケット `lab-products` に保存し、検索索引にも画像キーが反映される。アップロードだけが失敗した場合は、商品詳細でファイルを選び直せる。
- Chromium で PNG のアップロード後に、購入者が取得した画像のバイト列と選択したファイルが一致し、商品詳細で表示されることを確認した。テキストファイルは登録フォームで拒否された。画像リクエストだけ HTTP 503 にすると、登録済みの商品詳細で再試行して同じ商品IDに画像を保存できた。
- `docker compose config -q`、Gateway・Product の pytest 計6件、`make integration`、`make browser`、`make check` が成功。統合テストでは一般ユーザーからの画像登録が HTTP 403 になり、画像の削除後に取得すると HTTP 404 になることを確認した。

## 注文の滞留、同期照会の縮退、契約の互換性（2026-12-25 JST）

- `make recovery` で模擬決済を停止した。注文の `PAYING` 経過時間が33.3秒の時点で `OrderSagaStalled` の発火を確認し、Order の再起動後も同じ注文の滞留を検知した（43.3秒）。決済復帰後に同じ注文が `COMPLETED` になり、`PAYING` の経過時間は0秒、アラートは解消した。
- Chromium で在庫照会を HTTP 503 にしても商品詳細が表示され、在庫の取得不可を明示してカート追加を無効にした。配送照会を HTTP 503 にしたときも注文詳細が表示され、通常応答に戻すと配送履歴を再取得できた。
- Inventory と Shipping を実際に停止した。Nginx 経由で商品一覧と注文一覧を1リクエストで問い合わせ、GraphQL は各本体と取得不可の値を HTTP 200 で返し、補助情報の REST GET は両方 HTTP 503 を返した。再起動後は GraphQL の補助情報も取得でき、REST も HTTP 200 に戻った。GraphQL の応答時間は停止前123 ms、停止中89 ms、復旧後82 ms（各1回）。
- 契約チェックは作業ツリーと `HEAD` の比較に成功した。一時コピーで OpenAPI の既存経路削除、protobuf の既存フィールド番号変更、イベント v1 の版番号変更を個別に加え、3件とも拒否されることを確認した。GitHub Actions 上での実行は未確認。
- `docker compose config -q`、`promtool check config`、Order と Gateway の pytest 計10件、`make check`、`make integration`、`make e2e`（6ケース）、`make browser` が成功。Gateway の pytest で既存の lia 非推奨警告が1件出た。

## 基本シナリオのイベント実装整理（2026-12-25 JST）

- 注文状態と発行イベント、受信イベントと在庫操作の対応をコードで明示した。注文・引当・決済の再試行、配送の条件付き更新、検索の版管理は従来の契約に従う。全14種類のイベントから発行元と受信処理をたどれるようにした。[シーケンス](../sequence/README.md)
- 更新したイメージをローカル Compose で起動し、`docker compose config -q`、`make check`、`make test`（9サービス計19件）、`make integration`、`make e2e`（2方式×3決済結果の6件）が成功。Gateway の pytest で既存の lia 非推奨警告が1件出た。
- `make race` では在庫1点への8件の同時注文で、両方式とも配送登録1件、取消7件、在庫残数0を確認した。
- `make messages` で商品イベントの重複・逆順・削除、処理できないメッセージの DLQ 移動、注文確定イベントの再送で配送登録が重複しないことを確認した。

## システム全体図の関数表示と常駐受信（2026-12-25 JST）

- Node.js で7シナリオを両方式の設定で展開し、方式に依存しない例の重複を含む124場面で、関数表示に未定義値がなく、最後の段階が処理完了になることを確認した。
- ローカル Compose の Gateway のみを再ビルド・再起動し、Nginx 経由で Playwright の `check_flow` が成功。決済失敗の Choreography で、受信要求と応答の矢印が逆向きになり、受信要求時には在庫9点、業務処理後と削除後には10点と表示された。購読なしの通知、Search 固有の処理、幅375pxの表示も確認した。
- 確認対象はブラウザ内のサンプル再生。実キューの待ち時間や再配送は計測していない。

## 全体図のデスクトップ表示（2026-12-25 JST）

画面幅1180px以上では全体図を開いたときだけ幅を95%（上限1960px）に広げ、左に構成図と処理概要・DB差分、右に関数一覧を配置する。実行中の関数が一覧の外に出たら一覧内だけをスクロールする。

Chromium で ShippingRegistered を表示し、1280×720、1440×900、1920×1080、2360×1130 の各サイズでページ全体の横あふれがないことを確認した。構成図領域の幅は順に728、820、1093、1175px。Gateway 更新後、Nginx 経由の `check_flow` で幅1440pxの左右配置と関数選択・再生、幅375pxでの表示を確認した。
