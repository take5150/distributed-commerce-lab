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
