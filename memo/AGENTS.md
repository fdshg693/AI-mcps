# memo — メモ管理 MCP サーバー

タイトルと概要のメモを SQLite に保存し、MCP ツールとして CRUD と検索を提供する。検索はタイトルの部分一致と OpenAI embeddings。メモは `user_id` でスコープし、管理者ツールは `is_admin` でセッション単位に出す。詳細は [docs/](docs/)。

## 起動（cwd はアンブレラのルート）

```bash
uv run --package memo memo --user alice                         # stdio（Claude Desktop / VS Code）
TRANSPORT=http PORT=8080 uv run --package memo memo              # HTTP: /mcp?user=NAME&client_id=ID
uv run --package memo memo-admin                                 # ユーザー管理 Web UI（別プロセス、127.0.0.1:8090）
uv run --package memo memo-migrate [/path/to/memo.db]            # スキーマを最新に移行（idempotent）
uv run --package memo pytest mcps/memo/src/memo/tests/ -v
```

環境変数はプロセスの env を優先し、未設定のときだけ `mcps/memo/.env` を足す（既存の env は上書きしない）。FastMCP の API は記憶で書かず https://gofastmcp.com を確認する（[docs/CONVENTIONS.md](docs/CONVENTIONS.md)）。

## 直下

- `src/memo/` — 実装。依存は `server` → `service` → `repository` → `infra` の一方向（[src/memo/AGENTS.md](src/memo/AGENTS.md)）
- `docs/` — AI 向けの設計文書（英語）。モジュール責務・スキーマ・ツール・規約
- `usecase/` — システムプロンプトに載せる利用シナリオ（日本語）
- `sample_skills/` — memo を使うスキルの見本
- `README.md` — 人間向け概要（日本語）
- `TOOLS.md` — ツール一覧（日本語）
- `MERMAID.md` — プロセスのつながり
- `pyproject.toml` — パッケージ定義。実行はアンブレラのルートで `uv run --package memo ...`

## 詳細

- 規約 — [docs/CONVENTIONS.md](docs/CONVENTIONS.md)
- スキーマ・DB・移行 — [docs/SCHEMA.md](docs/SCHEMA.md) と [src/memo/AGENTS.md](src/memo/AGENTS.md)
- レイヤー・MCP ツール・管理者ツールの可視性 — [src/memo/server/mcp/AGENTS.md](src/memo/server/mcp/AGENTS.md) と [docs/TOOLS.md](docs/TOOLS.md)
- メモ・ユーザー・カテゴリの不変条件 — [src/memo/service/AGENTS.md](src/memo/service/AGENTS.md) と [docs/features/](docs/features/)
