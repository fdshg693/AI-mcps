## このフォルダだけを開いたとき

アンブレラ（fdshg693/AI）の `mcps/` として clone されている前提。共通の手順（Junction・フックの作り方、`_umbrella/` の扱い、2 段階コミット）は [repo-layout](../maintenance/docs/repo-layout.md#サブモジュールを単体で開く)。

- このリポジトリが変更の中心になるプランは `plans/` に書き、[plans/AGENTS.md](plans/AGENTS.md) の運用に従う。
- dynamic_prompt の管理画面は `dynamic_prompt/admin-web/`。語彙とクイズ一覧は管理 API 経由で、管理画面は Firestore を開かない。
- uv はアンブレラの workspace と `.venv` を使う。コマンドはアンブレラのルートで `uv run --package <name> ...`（`--project` は不要）。サブモジュール直下に `pyproject.toml` は置かない。
- MCP サーバーを足したら、アンブレラの `pyproject.toml` の `[tool.uv.workspace] members` に `mcps/<name>` を足す（[TEMPLATES.md](TEMPLATES.md)）。
- `.env` などのローカル設定を足したら、アンブレラの `registry/local-configs.yaml` と `registry/device-setup.yaml`（端末に必要な設定の一覧）にも書く。
- `dynamic_prompt` の Docker / Cloud Build のビルドコンテキストはこのフォルダのルート。アップロード対象は `.dockerignore`・`.gcloudignore` で絞っている。

## 規約の入口

共通は [TEMPLATES.md](TEMPLATES.md)。パッケージ固有は触るディレクトリの `AGENTS.md`（[memo](memo/AGENTS.md)、[dynamic_prompt](dynamic_prompt/AGENTS.md)）。

## ドキュメントの置き場所

- 人間向けの概要・起動手順は各パッケージの `README.md`（日本語）。ツール一覧は `TOOLS.md`（日本語）。
- そのディレクトリの地図と、外してはいけない注意は同階層の `AGENTS.md`。`CLAUDE.md` は `@./AGENTS.md` の 1 行だけ。
- 長文の設計はパッケージの `docs/` に置く。
