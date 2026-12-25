# `tests/` — pytest

実行はアンブレラのルートで `uv run --package dynamic_prompt pytest mcps/dynamic_prompt/server/tests/ -v`。

- `conftest.py` — 共有フィクスチャ
- `test_repo_contract.py` — SQLite と Firestore の契約
- `test_database.py` / `test_free_quiz.py` / `test_story_topics.py` / `test_status_transitions.py` — クイズ・語彙・話題の振る舞い。入口は `get_repo()`。行と PRAGMA は `sqlite_repo.connection._connect_db`。`test_free_quiz.py` の `TestGetQuizResultsText` だけは `tools.quiz.get_quiz_results` を入口にし、出力の文面を確かめる
- `test_migration.py` — 途中スキーマへのマイグレーション。入口は `sqlite_repo.schema`
- `test_config.py` / `test_config_source.py` / `test_config_source_write.py` / `test_config_validate.py` / `test_template.py` — 設定とテンプレート、`language` 引数の解決
- `test_admin_api.py` — 管理 REST（Bearer、reload、保存前検証、語彙とクイズ一覧）
- `test_quiz_gate.py` — クイズ入口（ハッシュ、クッキー、失敗回数、ゲート中の HTTP、所有者ごとの分離、ツールの送信 URL）
- `test_caller_scope.py` — 呼び出し元メールでの所有者の分離、呼び出しごとの学習言語（新旧両方のプロトコル）、`reload_config` の制限、空の許可リストの拒否
- `test_mcp_client.py` — MCP クライアント
- `test_tool_list.py` — 登録されたツール名。`main` を import して `list_tools` する
