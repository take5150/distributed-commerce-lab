# データ設計

金額はJPYの整数、時刻はUTC、外部サービスのIDは単なる値。PostgreSQLは4インスタンスで、他サービスへの外部キーやJOINは作らない。スキーマの詳細は各サービスの core/migrations に置く。

|所有者|主キー、索引|データ、不変条件、アクセスパターン|
|---|---|---|
|User|auth_user.id、username一意。Address.id、owner_id索引|Djangoのパスワードハッシュ、email、住所、宛名、郵便番号。ownerは同一DB内の外部キー。ログイン済み本人で絞る|
|Product|products.id 一意、category + price、categories.name 一意|name、brand、description、price、category名、attributes辞書、image、version。カテゴリ辞書と商品内表示名を併用。検索対象変更とpendingを1文書で更新。削除も版付きで残す|
|Cart|cart:{userId} のHash、field=商品ID|数量1〜999と任意の追加時表示価格をJSONで保存。旧形式の整数も読み取る。加算と置換にLuaを使いTTLを再設定。既定86400秒。AOFで再起動後も保持するが期限切れは復元しない|
|Inventory|Stock.id=商品ID、Reservation.id=注文ID|available非負、low_stock_threshold（残りわずかの基準）、version。商品ID昇順に行をロックし全行を検査後に減算。HELD→COMMITTEDで再減算しない。RELEASEDで一度だけ返却。PATCHはversion指定で比較更新|
|Order|Order.id UUID、(owner,key)一意|itemsに商品ID・名前・ブランド・カテゴリ・単価・数量・行合計を固定。total、shipping_method、shipping_fee、payment_method、recipient、postal_code、address、mode、scenario、state、traceを保存。最新100件を本人別に返す|
|Payment|Payment.id=注文ID|amount、payment_method、scenario、stateはPAID・FAILED・TIMEOUT・VOID。再試行は既存結果を返す|
|Shipping|PK id=注文ID、SK sk、GSI by_owner(owner,id)|METAが現在値。配送方法と発送時発行の模擬追跡番号を保持。H#0001等が履歴。OUT#版は未送信。GSIに載るownerはMETAだけ。履歴はQuery、複数配送はBatchGetItem。現在値の版条件と履歴、未送信をTransactWriteItemsで同時保存|
|Search|products の _id=商品ID、external version|name・brand・description=text、price=long、categoryとfacetsはkeyword。属性をkey=valueで索引化し無制限の動的マッピングを防ぐ。deletedを除外し、古い版の409は処理済みとする|

Order・Payment・InventoryにはOutbox(id,body,sent)とReceipt(event_id主キー)がある。システム間に共通テーブルは存在しない。送信済み履歴と重複判定キーは実験のため保持する。Productの未送信変更は最後の版に集約できる。Shippingの未送信探索は小規模向けのScanで、大規模では専用索引やストリームを検討する。

## DB状態一覧の列の棚卸し

[DB状態一覧](http://localhost:8095/#databases) の9ストア・18表について、保存時の項目と閲覧APIの取得列を照合した。管理者がレコードの特定、権限確認、配信の追跡に使う列を追加した。

|サービス・表|追加した列|閲覧対象外の項目と理由|
|---|---|---|
|User `auth_user`|`is_superuser`|ユーザー名、氏名、メールアドレス、パスワードハッシュは個人情報と認証情報のため除外|
|User `core_address`|なし|`recipient`、`postal_code`、`address` は配送先の個人情報のため除外|
|Product MongoDB `products`、`categories`|`_id` を文字列で表示|商品の `trace` は内部のトレース伝播情報のため除外。カテゴリの保存項目は全列表示|
|Product S3 `objects`|`ETag`、`StorageClass`|画像本体は一覧の対象外。形式 (`ContentType`) やユーザー定義メタデータはオブジェクトごとの追加リクエストが必要なため、一覧取得で得られるメタデータに限定|
|Cart `carts`|なし|カートキー、商品別の数量・追加時の表示価格、残りTTLを表示済み|
|Inventory `core_stock`、`core_reservation`|なし|保存項目は全列表示|
|Order `core_order`|なし|`recipient`、`postal_code`、`address` は個人情報、`key` は内部の冪等キー、`trace` は内部のトレース伝播情報のため除外|
|Payment `core_payment`|なし|保存項目は全列表示|
|Inventory・Order・Payment の各 `core_outbox`|`event`、`event_id`、`event_version`|送信本文の `body` から固定の3項目を表示し、`data` と `trace` は除外|
|Inventory・Order・Payment の各 `core_receipt`|なし|保存項目は受信イベントIDの `id` のみ。送信側の `event_id` と照合できる|
|Shipping `shipments`|`event`、`event_id`、`event_version`|未送信の `OUT#` 行で送信本文の3項目を表示し、`body` 本文は除外。現在値・履歴行のイベント列は NULL。配信後は `OUT#` 行が消える|
|Search `products`|なし|索引の文書ID・外部バージョンは登録時に商品 `id`・`version` を使うため、表示済みの項目と重複|

### ローカルでの確認（2026-12-25）

- `docker compose config -q` が成功し、変更した6サービスの再起動後にヘルスチェックが通過した。
- `make test` は9サービスで20件が通過した。配送の未送信行、現在値、不正な本文の各ケースを含む。
- `make integration` は9ストア・18表の列とページ分割、画像登録直後の `ETag` と `StorageClass` を確認した。
- `make browser` は管理者画面の商品表で `_id` が列と行詳細に表示されることを確認した。

## DB状態一覧の日時と並び順

|表|日時の取得元と先頭に表示する行|
|---|---|
|ユーザー、注文|登録日時、注文の作成日時の降順|
|MongoDBの商品・カテゴリ|MongoDBの `ObjectId` から秒精度の生成日時を表示し、`_id` の降順|
|S3の商品画像|S3の最終更新日時の降順。アップロード時に毎回新しいキーを発行するため、現行の画像ではアップロード日時に相当する|
|DynamoDBの配送・履歴|配送本体の作成日時は初回登録の履歴、履歴行はその記録日時、未送信行はイベントが持つ配送状態の記録日時。配送本体・履歴は `at`、未送信行は作成日時の降順でまとめて表示|
|住所、PostgreSQLの送信記録|自動採番IDの降順。送信記録の送信日時も表示する|
|在庫、引当、模擬決済、受信記録、カート、商品検索|保存内容から作成日時と新着順を判定できないため、IDまたはキー順|

表では日本時間で秒まで表示し、行詳細はAPIの日時表現を表示する。日時が不明な行は NULL と表示する。

ローカル確認（2026-12-25）では、Compose設定、pytest 20件、18表の統合テスト、ブラウザテストが通過した。統合テストでは日時順の表を最大2ページ取得して降順を検証した。ブラウザではMongoDBの作成日時が日本時間に変換され、「再取得」で先頭ページに戻ることを確認した。

## EC項目の追加と確認（2026-12-25）

- 既存注文は送料0円・通常配送・模擬カードとして扱い、合計金額は変更しない。既存の宛名・郵便番号は空欄。サンプル商品の未登録のブランドと説明だけを seed で補い、検索には商品更新イベントで反映する。
- 新規注文は Product の最新単価から明細を作り、Order が送料を足す。Cart の追加時価格は表示専用。支払いと配送の方式をイベントに載せ、配送先の個人情報は User と注文時点の Order に限定する。Gateway は保存用DBを持たない。
- Compose設定確認と対象pytest 6件が成功。Chromiumで検索完了を待ってから商品を開き、登録した宛先で Orbit ノートPC 14 を1点購入。商品128,000円、速達600円、模擬電子マネーの合計128,600円を確認。管理者APIで発送後、購入者の注文詳細に追跡番号を表示できた。
