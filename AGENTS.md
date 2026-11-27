## このフォルダだけを開いたとき

アンブレラ（fdshg693/AI）の `mcps/` として clone されている前提。共通の手順（Junction・フックの作り方、`_umbrella/` の扱い、2 段階コミット）は [repo-layout](../maintenance/docs/repo-layout.md#サブモジュールを単体で開く)。

- `plans/` はアンブレラの `plans/` への Junction。作成・変更したプランはアンブレラに属する。dynamic_prompt の管理 Web と Firestore 移行は [plans/dynamic-prompt-admin-firestore](plans/dynamic-prompt-admin-firestore/00-overview.md)。複数クイズと入口の認証は [plans/dynamic-prompt-quiz-access](plans/dynamic-prompt-quiz-access/00-overview.md)。
- uv はアンブレラの workspace と `.venv` を使う。コマンドはアンブレラのルートで `uv run --package <name> ...`（`--project` は不要）。サブモジュール直下に `pyproject.toml` は置かない。
- MCP サーバーを足したら、アンブレラの `pyproject.toml` の `[tool.uv.workspace] members` に `mcps/<name>` を足す（[TEMPLATES.md](TEMPLATES.md)）。
- `dynamic_prompt` の Docker / Cloud Build のビルドコンテキストはこのフォルダのルート。アップロード対象は `.dockerignore`・`.gcloudignore` で絞っている。

## 規約の入口

共通は [TEMPLATES.md](TEMPLATES.md)。パッケージ固有は触るディレクトリの `AGENTS.md`（[memo](memo/AGENTS.md)、[dynamic_prompt](dynamic_prompt/AGENTS.md)）。

## ドキュメントの置き場所

- 人間向けの概要・起動手順は各パッケージの `README.md`（日本語）。ツール一覧は `TOOLS.md`（日本語）。
- そのディレクトリの地図と、外してはいけない注意は同階層の `AGENTS.md`。`CLAUDE.md` は `@./AGENTS.md` の 1 行だけ。
- 長文の設計はパッケージの `docs/` に置く。
