# `migrations/` — スキーマ移行

`schema_version` に適用済みを記録し、未適用だけを順に当てる。移行は凍結スナップショット（後から変わるヘルパーを import しない）。手順は [docs/SCHEMA.md](../../../docs/SCHEMA.md)。

- `runner.py` — レジストリと `run_migrations`
- `m001_foreign_keys.py` — 外部キーなしの旧 DB を名前ベース FK へ
- `m002_user_id.py` — 名前キーを `users.id` / `user_id` へ
- `__main__.py` — `memo-migrate` の入口
