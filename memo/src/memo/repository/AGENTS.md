# `repository/` — データアクセス

SQLite のみ。認可もネットワークも持たない。メモのカテゴリ正規化は `category.py` にあり、`memo.py` がそれを使う（逆方向の import はしない）。

- `memo.py` — メモ CRUD。常に `user_id` でスコープ
- `category.py` — カテゴリ台帳。改名・削除のメモ追従は DB トリガー
- `user.py` — ユーザー台帳。削除は `users` 行だけ（残りは FK CASCADE）
- `embedding.py` — `memo_embeddings` のキャッシュ
