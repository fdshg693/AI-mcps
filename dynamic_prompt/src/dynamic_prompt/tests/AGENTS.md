# `tests/` — pytest

実行はアンブレラのルートで `uv run --package dynamic_prompt pytest mcps/dynamic_prompt/src/dynamic_prompt/tests/ -v`。

- `conftest.py` — 共有フィクスチャ
- `test_repo_contract.py` — SQLite と Firestore の契約
- `test_database.py` / `test_migration.py` / `test_status_transitions.py` — DB と語彙の状態遷移
- `test_config.py` / `test_config_source.py` / `test_config_source_write.py` / `test_template.py` — 設定とテンプレート
- `test_admin_api.py` — 管理 REST（Bearer と reload）
- `test_quiz_gate.py` — クイズ入口（ハッシュ、クッキー、失敗回数、ゲート中の HTTP）
- `test_free_quiz.py` / `test_story_topics.py` / `test_mcp_client.py` — クイズ、トピック、MCP クライアント
