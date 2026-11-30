# `tools/` — MCP ツール

`__init__.py` がサブモジュールを読み込んで登録する。各ツールは `resolve_caller()` のあと `service` を呼ぶ。

- `memo.py` — メモ 7 ツール。`is_admin` では他人のメモを触れない
- `category.py` — 作成と一覧だけ（更新・削除は Web）
- `user.py` — ユーザー管理 5 ツール（admin のみ）と `switch_user`
