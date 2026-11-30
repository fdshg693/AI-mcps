# `service/` — ドメインルール

MCP と Web の両方がここを通る。認可は持たない。メモは接続ユーザーの `user_id` にスコープし、管理者でも他ユーザーのメモは扱わない。

- `memo.py` — タイトル必須（trim）、カテゴリは登録済みだけ。セマンティック検索はネットワークを呼んでよい唯一のドメイン層で、埋め込みは `memo_embeddings` にキャッシュする。詳細は [docs/features/memo.md](../../../docs/features/memo.md)
- `user.py` — 名前は必須かつ不変。最後の管理者は削除も降格も不可。`switch_user` は安定したクライアント識別（stdio はプロセス単位、HTTP は `?client_id=`。再接続で変わる `Mcp-Session-Id` は使わない）と、今のユーザーを分ける。詳細は [docs/features/user.md](../../../docs/features/user.md)
- `category.py` — 名前必須。`OTHERS` は改名・削除不可。改名・削除のメモ追従はアプリ SQL ではなく DB トリガー。カテゴリはユーザーごとのテーブル。詳細は [docs/features/category.md](../../../docs/features/category.md)
