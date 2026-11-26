# `infra/` — 共有ゲートウェイ

ドメイン CRUD は置かない。スキーマの意味は [docs/SCHEMA.md](../../../docs/SCHEMA.md)。`users.id`（不変）がメモとカテゴリの参照先で、`name` はログイン名、管理者は `is_admin`。

- `database.py` — SQLite 接続（`foreign_keys=ON`）、`init_db()`、トリガー、シード
- `embedding.py` — OpenAI embedding。`OPENAI_API_KEY` を読む唯一の場所
