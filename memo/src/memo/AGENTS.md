# `memo` パッケージ — レイヤー

依存は一方向: `server/{mcp,web}` → `service` → `repository` → `infra`。`migrations` → `infra` も一方向で、`infra` は `migrations` を import しない。トランスポートは `repository` を直接呼ばない（例外は `authz` と `switch_user` のユーザー解決だけ）。モジュールごとの責務は [docs/FOLDER_STRUCTURE.md](../../docs/FOLDER_STRUCTURE.md)。

スキーマは SQLite（WAL）。`users.id` は不変で、メモとカテゴリは `user_id` で参照する。`users.name` は変更できるログイン名。管理者は名前ではなく `is_admin`。外部キーは ON で `ON DELETE CASCADE`（ユーザー削除はメモ・カテゴリ・embedding に伝播する）。メモとカテゴリの対応は非正規化した文字列で、改名の追従と削除時の `OTHERS` への付け替えは 2 つのトリガー（FK にしない。削除の挙動が行ごとに変わるため）。移行は `migrations/` の凍結スナップショット（後から変わるヘルパーを import しない。`m001` はトリガー SQL をインラインしている）。表定義と追加手順は [docs/SCHEMA.md](../../docs/SCHEMA.md)。

- `server/` — 入口。`mcp/` が MCP、`web/` が管理 UI
- `service/` — ドメイン不変条件（認可は持たない）
- `repository/` — SQLite だけのデータアクセス
- `infra/` — 接続・スキーマ定義・OpenAI embedding
- `migrations/` — バージョン管理付きスキーマ移行と、起動時の `init_db()`
- `tests/` — pytest
