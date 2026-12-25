# データ設計

金額はJPYの整数、時刻はUTC、外部サービスのIDは単なる値。PostgreSQLは4インスタンスで、他サービスへの外部キーやJOINは作らない。スキーマの詳細は各サービスの core/migrations に置く。

|所有者|主キー、索引|データ、不変条件、アクセスパターン|
|---|---|---|
|User|auth_user.id、username一意。Address.id、owner_id索引|Djangoのパスワードハッシュ、email、住所。ownerは同一DB内の外部キー。ログイン済み本人で絞る|
|Product|products.id 一意、category + price、categories.name 一意|name、price、category名、attributes辞書、image、version。カテゴリ辞書と商品内表示名を併用。検索対象変更とpendingを1文書で更新。削除も版付きで残す|
|Cart|cart:{userId} のHash、field=商品ID|数量1〜999。加算と置換にLuaを使いTTLを再設定。既定86400秒。AOFで再起動後も保持するが期限切れは復元しない|
|Inventory|Stock.id=商品ID、Reservation.id=注文ID|available非負、version。商品ID昇順に行をロックし全行を検査後に減算。HELD→COMMITTEDで再減算しない。RELEASEDで一度だけ返却。PATCHはversion指定で比較更新|
|Order|Order.id UUID、(owner,key)一意|itemsに商品ID・名前・単価・数量を固定。total、address、mode、scenario、state、traceを保存。最新100件を本人別に返す|
|Payment|Payment.id=注文ID|amount、scenario、stateはPAID・FAILED・TIMEOUT・VOID。再試行は既存結果を返す|
|Shipping|PK id=注文ID、SK sk、GSI by_owner(owner,id)|METAが現在値。H#0001等が履歴。OUT#版は未送信。GSIに載るownerはMETAだけ。履歴はQuery、複数配送はBatchGetItem。現在値の版条件と履歴、未送信をTransactWriteItemsで同時保存|
|Search|products の _id=商品ID、external version|name=text、price=long、categoryとfacetsはkeyword。属性をkey=valueで索引化し無制限の動的マッピングを防ぐ。deletedを除外し、古い版の409は処理済みとする|

Order・Payment・InventoryにはOutbox(id,body,sent)とReceipt(event_id主キー)がある。システム間に共通テーブルは存在しない。送信済み履歴と重複判定キーは実験のため保持する。Productの未送信変更は最後の版に集約できる。Shippingの未送信探索は小規模向けのScanで、大規模では専用索引やストリームを検討する。
