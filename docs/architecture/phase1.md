# Phase 1 の構成

最初の設計は [全体計画](plan.md) に記載した。独立した2つのDjangoプロジェクトをバックエンドネットワークで起動し、user-pg と mongo は専用ネットワークだけに所属させる。Userの認証はDjangoのUserモデルとJWTを使い、登録者が管理者権限を自己付与できないようにする。ProductはDRFの入力検証からPyMongoの操作をrepositoryに分離する。カテゴリと属性は商品単位の取得を優先し、注文後に変更可能とする。最初の検証は tests/integration/catalog.py で実施した。
