# `server/mcp/` — MCP サーバー

FastMCP の API は記憶で書かず https://gofastmcp.com を確認する。ツール一覧と引数は [docs/TOOLS.md](../../../../docs/TOOLS.md)。

管理者 5 ツールはタグ付きで、既定では隠す。実装は FastMCP の Component Visibility API（サーバーは `mcp.disable(tags=...)`、セッションは `ctx.enable_components()` / `disable_components()`。`admin_tools.py`）。`tools/list` を絞り込む middleware では再実装しない。`switch_user` は切り替え先の `is_admin` で、そのセッションの可視性を切り替える。無認証の HTTP でプロトコル 2026-07-28 を使うとセッションが無く、隠れたままになる。

- `main.py` — 入口。`--user` / `TRANSPORT`
- `instance.py` — `mcp` インスタンス。ツールはここから import する（`app.py` から import すると循環する）
- `app.py` — ツールの登録、`init_db()`、`/health`
- `auth.py` — 接続ユーザーの識別だけ
- `authz.py` — 登録確認と `is_admin`。メモは `caller["id"]` でスコープ
- `admin_tools.py` — 管理者ツールを既定で隠し、`switch_user` でセッション単位に出す
- `logging_middleware.py` — 監査ログ
- `tools/` — `@mcp.tool`。ドメインは `service` を呼ぶ
