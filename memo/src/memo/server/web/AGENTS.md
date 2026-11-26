# `server/web/` — 管理 UI

MCP とは別プロセス。同じ `memo.db` を読む。認証なし、バインド既定は `127.0.0.1:8090`。

- `main.py` — `memo-admin` の入口
- `app.py` — Starlette。ユーザー・メモ・カテゴリの REST。`is_admin` を編集できるのはここだけ
- `static/` — ビルド不要の HTML / CSS / JS
