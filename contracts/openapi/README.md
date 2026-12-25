# API仕様 v1

[OpenAPI 3.0.3](public.json) の基点は `http://localhost:8095/api`。末尾スラッシュなし。応答は成功時200でJSON（画像のみバイナリ）。書き込みは明記したもの以外 application/json。非公開経路に `Authorization: Bearer <token>` を付与する。ログインと登録の応答は token、username、admin。トークン有効期間4時間。401はBFFでの認証失敗、403は権限不足、400は入力・状態不正、404は対象なし、503は下流通信不可。

|経路|メソッドと入出力|認可|
|---|---|---|
|db-catalog|GETでサービス、ストア、閲覧できる表とページサイズを取得|管理者限定|
|db-rows/{store}/{table}|GETでcolumns、rows、moreを取得。pageは1始まり、1ページ25件。storeとtableはdb-catalogの組み合わせに限定|管理者限定|
|db-status/{store}|GETで指標名と整数値の組を取得。storeはuser、inventory、order、payment、cart、shipping、product、search、objects|管理者限定|
|user/register、user/login|POST username, password。登録時8文字以上|公開|
|user/me|GET、PATCH email。usernameとemailを返す|本人|
|user/addresses、user/addresses/{id}|GET一覧・個別、POST追加、PATCH変更、DELETE削除。本文 address|本人|
|product/products、product/products/{id}|GET一覧・個別、POST登録、PATCH部分更新、DELETE論理削除。name、price、category、attributes。一覧は q、category、ids（カンマ区切り）で絞り込み、最大200件|読取公開、変更管理者|
|product/categories|GET一覧、POST・DELETEはname指定。使用中の削除不可|同上|
|product/products/{id}/image、product/images/{key}|前者はPOST multipart/form-data の file（PNG/JPEG/WebP、4MBまで）またはDELETE。後者はGET|同上|
|inventory/stock|GET idsで照会。POST id,quantityで初期登録。PATCH id,quantity,versionで補充。version省略時は無条件加算|同上|
|cart/cart|GET itemsとttl、POST加算、PUT置換。書込はidとquantity。DELETEはidで個別、指定なしで全件|本人|
|order/orders、order/orders/{id}|GET一覧・個別、POST注文、DELETE取消。明細とstateを返す。履歴は新しい順に100件|本人|
|payment/payments|GET 模擬決済のid、amount、scenario、state|管理者|
|shipping/shipments、shipping/shipments/{id}|GET一覧はids対応、GET個別はhistory付き。PATCH status は SHIPPED → DELIVERED の順|本人、個別照会と変更は管理者も可。変更は管理者限定|
|shipping/shipments/manage|GETで全購入者の発送待ちと配達待ちを取得。各項目は注文ID、配送状態、状態更新日時|管理者限定|
|search/search|GET q、category、min、max、attr.属性名。例 `?category=PC&attr.color=silver&max=150000`。最大200件|公開|

## 注文例

ログインで受け取ったJWTと商品IDをセットして実行する。同じユーザー・同じキーの再送では最初の注文が返る。別注文は新しいキーで送る。itemsは商品IDから数量への辞書（1〜50品目、各1〜999個）。金額は必ずProductの現在値で計算する。

```bash
curl -s http://localhost:8095/api/order/orders \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-001' \
  -d '{"items":{"'"$PRODUCT_ID"'":1},"address":"テスト町1","mode":"orchestration","scenario":"success"}'
```

mode は orchestration（既定）または choreography。scenario は success（既定）、failure、timeout。注文IDでGETして最終結果を確認する。オーケストレーションは決済開始前、コレオグラフィは引当前だけ取消可能。

## GraphQL・内部通信

`/graphql` で直接照会できる。POST時はJSONのqueryに文字列を渡す。注文はJWT必須。複数商品の在庫はidsでまとめて取得し、複数注文の配送はDynamoDBのBatchGetItemに渡す。batchをfalseにすると比較用の個別在庫照会になる。totalはGraphQL Intの範囲超過を避けるため文字列で返す。

在庫の取得に失敗しても商品本体を返し、`availableQuantity` が `null` になる。取得に成功して在庫がなければ `0` を返す。従来の `available: Int!` は互換用に残し、取得に失敗した場合は `0` を返す。配送の取得に失敗した場合も注文本体を返し、`shipping: null` と `shippingUnavailable: true` を返す。取得が成功して配送が未登録の場合は `shippingUnavailable: false` になる。

```graphql
{ products(batch: true) { id name price category attributes availableQuantity } }
```
```graphql
{ orders { id total state items shipping shippingUnavailable } }
```

個別照会は `product(id:"商品ID")` と `order(id:"注文ID")`。内部の `inventory:50051` は [proto](../proto/inventory.proto) のGetとChange。Changeはreserve・commit・release・abortと注文ID、数量辞書を受ける。環境変数 INVENTORY_PROTOCOL=rest で POST /internal/{action} に切替可能。Paymentの POST /internal/pay と DELETE /internal/pay は注文IDで一意。内部変更はサービスキーを要しBFFからは転送しない。
