# `sqlite_repo/` — SQLite 実装

`base.py` の Protocol に合わせる。スキーマ変更の手順は [docs/SCHEMA.md](../../../../docs/SCHEMA.md)。

- `connection.py` — 接続
- `schema.py` — テーブル定義とマイグレーション
- `vocab.py` / `quiz.py` / `topic.py` — 語彙・クイズ・ストーリートピック
- `gate.py` — 資格情報（1 行）・一時キー・失敗回数
