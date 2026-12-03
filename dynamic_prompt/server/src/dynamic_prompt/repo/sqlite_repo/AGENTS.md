# `sqlite_repo/` — SQLite 実装

`base.py` の Protocol に合わせる。パッケージ直下の公開は `build_sqlite_repo`。語彙・クイズ・話題・ゲートの SQL は各モジュールの関数で、`Sqlite*Repo` がそれを呼ぶ。管理用の一覧・更新・削除も、同じメソッドを SQL 側の関数に持つ。スキーマ変更の手順は [docs/SCHEMA.md](../../../../../docs/SCHEMA.md)。

- `connection.py` — 接続
- `schema.py` — テーブル定義とマイグレーション
- `vocab.py` / `quiz.py` / `topic.py` — 語彙・クイズ・ストーリートピック
- `gate.py` — 資格情報（1 行）・一時キー・失敗回数
