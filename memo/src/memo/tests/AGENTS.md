# `tests/` — pytest

`conftest.py` が DB を一時ファイルへ向け、各テスト前に空にして `admin` と `OTHERS` を入れ直す。実行はアンブレラのルートで `uv run --package memo pytest mcps/memo/src/memo/tests/ -v`。

- `test_memo_repository.py` / `test_category_repository.py` / `test_user_repository.py` / `test_embedding_repository.py` — repository
- `test_category_service.py` / `test_semantic_search.py` — service（embedding は monkeypatch）
- `test_migrations.py` — `m001` → `m002`
- `test_admin_server.py` — 管理 UI の REST
- `test_mcp_client.py` — MCP クライアント経由。管理者ツールの可視性を含む
