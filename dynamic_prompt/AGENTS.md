# dynamic_prompt — 外国語学習 MCP サーバー

会話中の未知語を蓄積し、`unlearned → wrong → memory_test` の状態遷移で忘却対策の再出題を行う。同じプロセスで Starlette + SSE のクイズ Web UI を起動する。配線は [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)、DB は [docs/SCHEMA.md](docs/SCHEMA.md)、デプロイは [docs/INFRA.md](docs/INFRA.md)。ツールの役割と呼び出し順は [TOOLS.md](TOOLS.md)。

## 起動（cwd はアンブレラのルート）

```bash
uv run --package dynamic_prompt dynamic_prompt                       # stdio。クイズ Web も起動（既定 http://127.0.0.1:8765）
TRANSPORT=http PORT=8080 uv run --package dynamic_prompt dynamic_prompt  # HTTP（Cloud Run 等）
uv run --package dynamic_prompt python mcps/dynamic_prompt/server/validate.py
uv run --package dynamic_prompt pytest mcps/dynamic_prompt/server/tests/ -v
```

`fastmcp run <file>` は `mcp` を二重生成してツールが 0 個になる。エントリポイント `dynamic_prompt` で起動する。YAML はローカルの `prompts/` か `PROMPTS_URI=gs://...`。ConfigStore は TTL キャッシュ（[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)）。

編集後の検査は上の `server/validate.py`。見るのは手元の `prompts/` だけで、`PROMPTS_URI` があっても GCS は見ない。

## 直下

- `server/` — MCP サーバーとクイズ Web。import パッケージは `server/src/dynamic_prompt/`。検証は `server/validate.py`、テストは `server/tests/`
- `admin-web/` — Next.js の管理画面。ローカルは [admin-web/README.md](admin-web/README.md)、本番は [docs/INFRA.md](docs/INFRA.md)
- `infra/` — Docker / Cloud Build / Terraform の定義。コマンドは置かない
- `prompts/` — 挙動を決める YAML。未設定の `PROMPTS_URI` はここ
- `docs/` — アーキテクチャ・スキーマ・インフラ（英語）
- `Taskfile.yml` と `taskfiles/` — 手元とクラウド、MCP と管理 Web を分けたタスク。実行はパッケージルートで `task`
- `README.md` — 人間向け概要（日本語）
- `TOOLS.md` — ツールの役割と呼び出し順
- `MERMAID.md` — サービス構成、認証境界、インフラ
- `NEXT.md` — 未着手の改善メモ
- `pyproject.toml` — パッケージ定義。実行はアンブレラのルートで `uv run --package dynamic_prompt dynamic_prompt`
- `.env.example` — 環境変数の見本。実体の `.env` は gitignore

## 管理 Web

ローカルでは MCP を Firestore エミュレータ（`127.0.0.1:8085`）に向ける。管理画面は Firestore を開かない。MCP は `TRANSPORT=http`、`DATA_BACKEND=firestore`、`MCP_ADMIN_TOKEN` 付きで起動し、`admin-web/` で `pnpm dev` する。トークンと `ADMIN_EMAIL` は `admin-web/.env` に置く。詳細は [admin-web/README.md](admin-web/README.md)。本番の Cloud Run サービス `dynamic-prompt-admin` は [docs/INFRA.md](docs/INFRA.md)。

公開 HTTP（HTTP かつ Firestore）の問題文は、`quiz_gate.py` がクイズの所有者ごとのパスワード・一時キー・クッキーで守る。パスワードの無い所有者のクイズは開かない。所有者ごとの固定パスワードの設定・失効と、リンクの再発行・個別失効は管理画面の「クイズ」（`/quizzes`）から行う。手順は [admin-web/README.md](admin-web/README.md)。プランはこのパッケージ直下には置かない。
