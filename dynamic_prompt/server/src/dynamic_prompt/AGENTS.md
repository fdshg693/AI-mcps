# `dynamic_prompt` パッケージ

配線とリクエストの流れは [docs/ARCHITECTURE.md](../../../docs/ARCHITECTURE.md)。DB の中身は [docs/SCHEMA.md](../../../docs/SCHEMA.md)。

- `mcp.py` — `FastMCP` インスタンス。入口と HTTP の組み立ては `main.py`
- `main.py` — 入口。dotenv のあとで `tools` を登録する。stdio では `quiz_stdio.start_quiz_server` を呼ぶ。HTTP は `quiz_stdio` を import せず、管理ルートを `Mount("/")` より前に展開する。OAuth が有効で `ALLOWED_EMAILS` が空なら全員拒否
- `admin_api.py` — `GET /admin/api/health`、`POST /admin/api/reload-config`、`POST /admin/api/validate-config`（候補の検証。ストレージは変えない）、クイズ入口（`/admin/api/quiz-gate`）、語彙（`GET/PATCH/DELETE /admin/api/vocab`）、クイズ一覧（`GET /admin/api/quizzes`）。`MCP_ADMIN_TOKEN` があるときだけ載る。Bearer 不一致は 401、reload 成功は 202、失敗は 500。検証の不合格は 400 と理由の配列、合格は 200。パスワードの平文は保存も応答もしない
- `config_validate.py` — 保存前の検証。候補（上書きまたは削除）を、起動中の設定ソースの他ファイルと重ねて判定する。ストレージは変えない
- `tools/` — 14 個の `@mcp.tool`。登録は `tools/__init__.py` だけ。DB は `get_repo()` 経由。ゲート中の送信 URL にだけ一時キーが付く
- `quiz_gate.py` — 公開 HTTP の入口。パスワード照合、一時キー、クッキー、失敗回数。資格情報・クッキー・世代・ロックはクイズの所有者ごと。HTTP かつ Firestore でパスワードの無い所有者は `closed`。期限とロック段数はここの定数。slug からクイズと所有者を引く `find_quiz_by_slug` もここ(公開 Web と管理 API が使う)
- `quiz_server.py` — ルート、SSE、ブラウザ向け JSON。キューと待受ポートを持つ。起動はしない
- `quiz_stdio.py` — stdio のときだけ使う起動（ポートプール、デーモンスレッド、atexit）。HTTP は import しない
- `static/` — クイズ UI（ビルド不要）
- `language.py` — ツールの `language` 引数から学習言語を決める（`resolve_language`）。サーバーは言語を保存しない
- `session.py` — 検証済みトークンの呼び出し元メール（`caller_email`）。メールが無いプロセスは空
- `models.py` — frozen dataclass
- `config.py` / `config_source.py` — YAML の読み込みと TTL キャッシュ。ローカルか GCS
- `migrate_to_firestore.py` — SQLite から Firestore への移行。パッケージ内に残し、`python -m dynamic_prompt.migrate_to_firestore`
- `repo/` — バックエンド非依存のリポジトリ

YAML はパッケージルートの `prompts/`。テストは `server/tests/`。検証スクリプトは `server/validate.py`（手元の `prompts/` だけを見る。`PROMPTS_URI` は見ない）。
