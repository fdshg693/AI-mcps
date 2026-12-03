# `repo/` — データアクセス

呼び出し側は `get_repo()` の `RepoBundle`（`vocab` / `quiz` / `topic` / `gate`）だけを使う。`gate` は資格情報・一時キー・失敗回数。バックエンドは `DATA_BACKEND`（既定 `sqlite`、`firestore` 可）。テーブル定義と移行は [docs/SCHEMA.md](../../../../docs/SCHEMA.md)。

- `__init__.py` — `init_repo()` / `get_repo()`
- `base.py` — Protocol と、語彙ステータスの3文字列（`unlearned` / `wrong` / `memory_test`）。新しいバックエンドはこれを実装し、SQLite と同じ戻り値（時刻は ISO 8601 文字列、ID は整数）にする
- `sqlite_repo/` — SQLite 実装
- `firestore_repo/` — Firestore 実装。時刻変換と採番は `support.py`。組み立ては `build_firestore_repo`
