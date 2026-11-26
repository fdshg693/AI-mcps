# `dynamic_prompt` パッケージ

配線とリクエストの流れは [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md)。DB の中身は [docs/SCHEMA.md](../../docs/SCHEMA.md)。

- `main.py` — `mcp` インスタンスと入口。stdio ではクイズサーバーも起動する。HTTP では管理ルートを `Mount("/")` より前に展開する
- `admin_api.py` — `GET /admin/api/health` と `POST /admin/api/reload-config`。`MCP_ADMIN_TOKEN` があるときだけ載る。Bearer 不一致は 401、reload 成功は 202、失敗は 500
- `tools.py` — 13 個の `@mcp.tool`。DB は `get_repo()` 経由
- `quiz_server.py` — Starlette + SSE のクイズ Web
- `static/` — クイズ UI（ビルド不要）
- `session.py` — 現在の学習言語
- `models.py` — frozen dataclass
- `config.py` / `config_source.py` — YAML の読み込みと TTL キャッシュ。ローカルか GCS
- `prompts/` — 挙動を決める YAML
- `validate.py` — YAML の整合性チェック
- `database.py` — 旧 API の互換 shim。新規コードは `get_repo()`
- `migrate_to_firestore.py` — SQLite から Firestore への移行
- `repo/` — バックエンド非依存のリポジトリ
- `tests/` — pytest
