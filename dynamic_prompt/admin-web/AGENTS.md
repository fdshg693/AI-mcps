<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

# `admin-web/` — 管理画面

手順は [README.md](README.md)。本番の Cloud Run は [docs/INFRA.md](../docs/INFRA.md) の `dynamic-prompt-admin`。

- `src/auth.ts` / `src/proxy.ts` — Google サインインと、`login`・`api/auth` 以外の保護
- `src/lib/vocab.ts` — 語彙の一覧・更新・削除。管理 API を呼ぶ。Bearer はサーバだけ。更新は `status` と `context` だけ
- `src/app/(app)/quizzes/` — クイズ入口。一覧も管理 API。パスワードとリンクの書き込みは `/api/quiz-gate` 経由で MCP の管理 API
- `src/lib/gcs.ts` / `src/lib/mcp-client.ts` — YAML の保存と、保存後の reload。GCS は `gcs.ts` のまま
- ダッシュボードの接続先は `SERVICE_URL` / `MCP_ENDPOINT` / `ADMIN_SERVICE_URL` / `IMAGE_REPO`。イメージビルド時の terraform output。未設定なら「未設定」
